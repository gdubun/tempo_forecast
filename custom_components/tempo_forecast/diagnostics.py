"""Diagnostics : entrées et sorties du dernier calcul, sans identifiants."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import TempoConfigEntry
from .const import CONF_CLIENT_ID, CONF_CLIENT_SECRET

TO_REDACT = {CONF_CLIENT_ID, CONF_CLIENT_SECRET}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TempoConfigEntry
) -> dict[str, Any]:
    """Diagnostics de l'entrée."""
    data = entry.runtime_data.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "today": data.today.isoformat(),
        "stock": asdict(data.stock),
        "official": {d.isoformat(): c.value for d, c in data.official.items()},
        "ecowatt": {d.isoformat(): level for d, level in data.ecowatt.items()},
        "warnings": data.warnings,
        "forecasts": [
            {
                **{k: v for k, v in asdict(fc).items() if k not in ("day", "probabilities")},
                "day": fc.day.isoformat(),
                "probabilities": {c.value: p for c, p in (fc.probabilities or {}).items()},
            }
            for fc in data.forecasts
        ],
    }
