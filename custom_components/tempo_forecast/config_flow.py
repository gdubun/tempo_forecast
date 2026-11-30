"""Config flow de Tempo Forecast."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import RteApiError, RteAuthError, RteClient
from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_MAX_CONSECUTIVE_RED,
    CONF_RED_BASE_THRESHOLD,
    CONF_RED_LAMBDA1,
    CONF_RED_LAMBDA2,
    DEFAULT_RED_BASE_THRESHOLD_MW,
    DEFAULT_RED_LAMBDA1,
    DEFAULT_RED_LAMBDA2,
    DOMAIN,
)

CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CLIENT_ID): TextSelector(),
        vol.Required(CONF_CLIENT_SECRET): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)

MONTH_KEYS = {
    11: "threshold_nov",
    12: "threshold_dec",
    1: "threshold_jan",
    2: "threshold_feb",
    3: "threshold_mar",
}


class TempoForecastConfigFlow(ConfigFlow, domain=DOMAIN):
    """Gère la configuration via l'UI."""

    VERSION = 1

    async def _validate(self, user_input: dict[str, Any]) -> str | None:
        client = RteClient(
            async_get_clientsession(self.hass),
            user_input[CONF_CLIENT_ID],
            user_input[CONF_CLIENT_SECRET],
        )
        try:
            await client.async_get_token()
        except RteAuthError:
            return "invalid_auth"
        except RteApiError:
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Étape initiale : identifiants API RTE."""
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_CLIENT_ID])
            self._abort_if_unique_id_configured()
            if (error := await self._validate(user_input)) is None:
                return self.async_create_entry(title="Tempo Forecast", data=user_input)
            errors["base"] = error
        return self.async_show_form(step_id="user", data_schema=CREDENTIALS_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Identifiants refusés : redemander."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Saisie de nouveaux identifiants."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if (error := await self._validate(user_input)) is None:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), unique_id=user_input[CONF_CLIENT_ID], data=user_input
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=CREDENTIALS_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> TempoForecastOptionsFlow:
        """Options : calibration de l'heuristique rouge."""
        return TempoForecastOptionsFlow()


def _number(step: float | str, minimum: float, maximum: float) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=minimum, max=maximum, step=step, mode=NumberSelectorMode.BOX)
    )


class TempoForecastOptionsFlow(OptionsFlowWithReload):
    """Paramètres de calibration (seuils rouges, ressort de la courbe guide)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Formulaire unique."""
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_RED_BASE_THRESHOLD: {
                        str(month): float(user_input[key]) for month, key in MONTH_KEYS.items()
                    },
                    CONF_RED_LAMBDA1: float(user_input[CONF_RED_LAMBDA1]),
                    CONF_RED_LAMBDA2: float(user_input[CONF_RED_LAMBDA2]),
                    CONF_MAX_CONSECUTIVE_RED: int(user_input[CONF_MAX_CONSECUTIVE_RED]),
                }
            )

        thresholds = options.get(CONF_RED_BASE_THRESHOLD, {})
        fields: dict[Any, Any] = {
            vol.Required(
                key, default=thresholds.get(str(month), DEFAULT_RED_BASE_THRESHOLD_MW[month])
            ): _number(100, 40000, 110000)
            for month, key in MONTH_KEYS.items()
        }
        fields[
            vol.Required(
                CONF_RED_LAMBDA1, default=options.get(CONF_RED_LAMBDA1, DEFAULT_RED_LAMBDA1)
            )
        ] = _number("any", 0, 0.2)
        fields[
            vol.Required(
                CONF_RED_LAMBDA2, default=options.get(CONF_RED_LAMBDA2, DEFAULT_RED_LAMBDA2)
            )
        ] = _number("any", 0, 0.05)
        fields[
            vol.Required(CONF_MAX_CONSECUTIVE_RED, default=options.get(CONF_MAX_CONSECUTIVE_RED, 0))
        ] = _number(1, 0, 22)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
