"""Config flow de Tempo Forecast."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class TempoForecastConfigFlow(ConfigFlow, domain=DOMAIN):
    """Gère la configuration via l'UI."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Étape initiale : identifiants API RTE."""
        # TODO: formulaire client_id / client_secret + validation via api.RteClient.
        raise NotImplementedError
