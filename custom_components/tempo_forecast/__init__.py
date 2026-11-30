"""Intégration Home Assistant : prévision des couleurs Tempo (RTE)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RteClient
from .const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from .coordinator import TempoForecastCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]

type TempoConfigEntry = ConfigEntry[TempoForecastCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: TempoConfigEntry) -> bool:
    """Configure l'intégration à partir d'une config entry."""
    client = RteClient(
        async_get_clientsession(hass), entry.data[CONF_CLIENT_ID], entry.data[CONF_CLIENT_SECRET]
    )
    coordinator = TempoForecastCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TempoConfigEntry) -> bool:
    """Décharge une config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
