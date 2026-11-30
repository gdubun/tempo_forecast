"""Intégration Home Assistant : prévision des couleurs Tempo (RTE)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configure l'intégration à partir d'une config entry."""
    # TODO: créer le client RTE + coordinator, premier refresh, forward des plateformes.
    raise NotImplementedError


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Décharge une config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
