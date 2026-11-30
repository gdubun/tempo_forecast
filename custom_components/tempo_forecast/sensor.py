"""Capteurs Tempo : prévision J+1..J+N, couleurs officielles, stocks restants."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TempoConfigEntry
from .calendar_rules import TempoColor
from .const import DOMAIN, FORECAST_HORIZON_DAYS
from .coordinator import TempoData, TempoForecastCoordinator
from .explain import confidence_note, confidence_summary
from .forecast import DayForecast, Method

COLOR_OPTIONS = [c.value for c in TempoColor]
ECOWATT_STATES = {1: "vert", 2: "orange", 3: "rouge"}
ECOWATT_OPTIONS = list(ECOWATT_STATES.values())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TempoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crée les entités capteur."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        TempoForecastSensor(coordinator, offset) for offset in range(1, FORECAST_HORIZON_DAYS + 1)
    ]
    entities += [
        TempoConfidenceSensor(coordinator, offset) for offset in range(1, FORECAST_HORIZON_DAYS + 1)
    ]
    entities += [TempoOfficialSensor(coordinator, offset) for offset in (0, 1)]
    entities += [TempoStockSensor(coordinator, desc) for desc in STOCK_SENSORS]
    entities += [TempoNextRedSensor(coordinator), TempoEcoWattSensor(coordinator)]
    async_add_entities(entities)


class TempoEntity(CoordinatorEntity[TempoForecastCoordinator]):
    """Base commune : un appareil « service » par entrée."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TempoForecastCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Tempo Forecast",
            manufacturer="RTE (données)",
            entry_type=DeviceEntryType.SERVICE,
        )


class _DayEntity(TempoEntity):
    """Entité liée à la prévision de J+offset."""

    def __init__(self, coordinator: TempoForecastCoordinator, key: str, offset: int) -> None:
        super().__init__(coordinator, key)
        self._offset = offset
        self._attr_translation_placeholders = {"offset": str(offset)}

    @property
    def _forecast(self) -> DayForecast | None:
        forecasts = self.coordinator.data.forecasts
        return forecasts[self._offset - 1] if len(forecasts) >= self._offset else None


class TempoForecastSensor(_DayEntity, SensorEntity):
    """Couleur prévue pour J+offset."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = COLOR_OPTIONS
    _attr_translation_key = "forecast"

    def __init__(self, coordinator: TempoForecastCoordinator, offset: int) -> None:
        super().__init__(coordinator, f"forecast_j{offset}", offset)

    @property
    def native_value(self) -> str | None:
        fc = self._forecast
        if fc is None or fc.method is Method.NO_DATA:
            return None
        return fc.color.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fc = self._forecast
        if fc is None:
            return {}
        probs = fc.probabilities or {}
        return {
            "date": fc.day.isoformat(),
            "method": fc.method.value,
            "confidence": _round(fc.confidence, 3),
            "confidence_pct": fc.confidence_pct,
            "confidence_note": confidence_note(fc),
            "confidence_summary": confidence_summary(fc),
            "p_bleu": _round(probs.get(TempoColor.BLUE), 3),
            "p_blanc": _round(probs.get(TempoColor.WHITE), 3),
            "p_rouge": _round(probs.get(TempoColor.RED), 3),
            "peak_residual_mw": _round(fc.peak_residual_mw, 0),
            "red_threshold_mw": _round(fc.red_threshold_mw, 0),
            "net_consumption_mw": _round(fc.net_consumption_mw, 0),
            "white_threshold_mw": _round(fc.white_threshold_mw, 0),
            "cn_norm": _round(fc.cn_norm, 3),
            "seuil_br": _round(fc.seuil_br, 3),
            "reliability": fc.reliability.value,
            "renewable_estimated": fc.renewable_estimated,
            "consumption_from_weekly": fc.consumption_from_weekly,
            "red_remaining_after": fc.red_remaining,
            "white_remaining_after": fc.white_remaining,
            "ecowatt": self.coordinator.data.ecowatt.get(fc.day),
        }


class TempoConfidenceSensor(_DayEntity, SensorEntity):
    """Confiance (%) dans la couleur prévue pour J+offset, avec sa note explicative."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "confidence"

    def __init__(self, coordinator: TempoForecastCoordinator, offset: int) -> None:
        super().__init__(coordinator, f"confidence_j{offset}", offset)

    @property
    def native_value(self) -> int | None:
        fc = self._forecast
        return None if fc is None else fc.confidence_pct

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fc = self._forecast
        if fc is None:
            return {}
        return {
            "date": fc.day.isoformat(),
            "color": None if fc.method is Method.NO_DATA else fc.color.value,
            "summary": confidence_summary(fc),
            "note": confidence_note(fc),
        }


class TempoOfficialSensor(TempoEntity, SensorEntity):
    """Couleur officielle publiée par RTE (J ou J+1)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = COLOR_OPTIONS

    def __init__(self, coordinator: TempoForecastCoordinator, offset: int) -> None:
        key = "official_today" if offset == 0 else "official_tomorrow"
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._offset = offset

    @property
    def native_value(self) -> str | None:
        color = self.coordinator.data.official_color(self._offset)
        return color.value if color else None


@dataclass(frozen=True, slots=True)
class StockDescription:
    """Description d'un capteur de stock."""

    key: str
    value: Callable[[TempoData], int]


STOCK_SENSORS = (
    StockDescription("red_remaining", lambda d: d.stock.red),
    StockDescription("white_remaining", lambda d: d.stock.white),
    StockDescription("blue_remaining", lambda d: d.stock.blue),
    StockDescription("red_drawn", lambda d: d.stock.red_drawn),
)


class TempoStockSensor(TempoEntity, SensorEntity):
    """Jours restants / tirés dans l'année Tempo (selon les couleurs officielles)."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "j"

    def __init__(self, coordinator: TempoForecastCoordinator, desc: StockDescription) -> None:
        super().__init__(coordinator, desc.key)
        self._attr_translation_key = desc.key
        self._desc = desc

    @property
    def native_value(self) -> int:
        return self._desc.value(self.coordinator.data)


class TempoNextRedSensor(TempoEntity, SensorEntity):
    """Date du prochain jour rouge prévu dans l'horizon (inconnu si aucun)."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_translation_key = "next_red"

    def __init__(self, coordinator: TempoForecastCoordinator) -> None:
        super().__init__(coordinator, "next_red")

    @property
    def _next(self) -> DayForecast | None:
        return next(
            (fc for fc in self.coordinator.data.forecasts if fc.color is TempoColor.RED), None
        )

    @property
    def native_value(self) -> dt.date | None:
        fc = self._next
        return fc.day if fc else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fc = self._next
        probabilities = {
            f.day.isoformat(): _round((f.probabilities or {}).get(TempoColor.RED), 3)
            for f in self.coordinator.data.forecasts
        }
        if fc is None:
            return {"red_probabilities": probabilities}
        return {
            "days_until": fc.horizon,
            "p_rouge": _round((fc.probabilities or {}).get(TempoColor.RED), 3),
            "method": fc.method.value,
            "reliability": fc.reliability.value,
            "red_probabilities": probabilities,
        }


class TempoEcoWattSensor(TempoEntity, SensorEntity):
    """Signal EcoWatt du jour (vert / orange / rouge), J+1..J+3 en attributs."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ECOWATT_OPTIONS
    _attr_translation_key = "ecowatt"

    def __init__(self, coordinator: TempoForecastCoordinator) -> None:
        super().__init__(coordinator, "ecowatt")

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        return ECOWATT_STATES.get(data.ecowatt.get(data.today, 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            day.isoformat(): ECOWATT_STATES.get(level)
            for day, level in sorted(self.coordinator.data.ecowatt.items())
        }


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)
