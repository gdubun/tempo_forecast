"""Coordinator : récupère les données RTE et calcule la prévision."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .aggregation import build_day_inputs, merge_consumption, stock_from_calendar
from .api import PARIS, RteApiError, RteAuthError, RteClient, Series
from .calendar_rules import TempoColor, tempo_year_start
from .const import (
    CONF_MAX_CONSECUTIVE_RED,
    CONF_RED_BASE_THRESHOLD,
    CONF_RED_LAMBDA1,
    CONF_RED_LAMBDA2,
    DEFAULT_RED_BASE_THRESHOLD_MW,
    DEFAULT_RED_LAMBDA1,
    DEFAULT_RED_LAMBDA2,
    DOMAIN,
    FORECAST_HORIZON_DAYS,
)
from .forecast import DayForecast, TempoStock, compute_forecast
from .red_channel import RedParams

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = dt.timedelta(minutes=60)


@dataclass(slots=True)
class TempoData:
    """Résultat d'une mise à jour."""

    today: dt.date
    stock: TempoStock  # après la couleur du jour, avant J+1
    forecasts: list[DayForecast]
    official: dict[dt.date, TempoColor]
    ecowatt: dict[dt.date, int]
    warnings: list[str] = field(default_factory=list)

    def official_color(self, offset: int) -> TempoColor | None:
        """Couleur officielle de J+offset si publiée."""
        return self.official.get(self.today + dt.timedelta(days=offset))


def red_params_from_options(options: dict) -> RedParams:
    """Paramètres de l'heuristique rouge à partir des options de l'entrée."""
    thresholds = dict(DEFAULT_RED_BASE_THRESHOLD_MW)
    for month, value in (options.get(CONF_RED_BASE_THRESHOLD) or {}).items():
        thresholds[int(month)] = float(value)
    max_consecutive = int(options.get(CONF_MAX_CONSECUTIVE_RED, 0)) or None
    return RedParams(
        base_threshold_mw=thresholds,
        lambda1=float(options.get(CONF_RED_LAMBDA1, DEFAULT_RED_LAMBDA1)),
        lambda2=float(options.get(CONF_RED_LAMBDA2, DEFAULT_RED_LAMBDA2)),
        max_consecutive=max_consecutive,
    )


class TempoForecastCoordinator(DataUpdateCoordinator[TempoData]):
    """Rafraîchit la prévision Tempo toutes les heures."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: RteClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _optional(self, coro, label: str, warnings: list[str], default):
        """Source non bloquante : en cas d'erreur, valeur par défaut + avertissement."""
        try:
            return await coro
        except RteAuthError:
            raise
        except RteApiError as err:
            _LOGGER.warning("Source %s indisponible : %s", label, err)
            warnings.append(f"{label}: {err}")
            return default

    async def _async_update_data(self) -> TempoData:
        today = dt_util.now().astimezone(PARIS).date()
        tomorrow = today + dt.timedelta(days=1)
        warnings: list[str] = []
        empty: Series = {}
        try:
            calendar, short_term, renewable, weekly, ecowatt = await asyncio.gather(
                self.client.async_get_tempo_calendar(
                    tempo_year_start(today), today + dt.timedelta(days=2)
                ),
                self.client.async_get_consumption_short_term(),
                self.client.async_get_renewable_forecast(),
                self._optional(
                    self.client.async_get_consumption_weekly(), "weekly", warnings, empty
                ),
                self._optional(self.client.async_get_ecowatt(), "ecowatt", warnings, None),
            )
        except RteAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RteApiError as err:
            raise UpdateFailed(str(err)) from err

        if ecowatt is None:
            # EcoWatt est limité à 1 appel / 15 min : on garde la dernière valeur connue.
            previous = self.data.ecowatt if self.data else {}
            ecowatt = {d: lvl for d, lvl in previous.items() if d >= today}

        stock = stock_from_calendar(calendar, tomorrow)
        inputs = build_day_inputs(
            today,
            FORECAST_HORIZON_DAYS,
            merge_consumption(short_term, weekly),
            renewable,
            ecowatt=ecowatt,
            official=calendar,
            short_term_hours=short_term.keys(),
        )
        forecasts = compute_forecast(
            inputs, stock, red_params_from_options(dict(self.config_entry.options))
        )
        return TempoData(
            today=today,
            stock=stock,
            forecasts=forecasts,
            official={d: c for d, c in calendar.items() if d >= today},
            ecowatt=ecowatt,
            warnings=warnings,
        )
