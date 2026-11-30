"""Capteurs : couleur prévue pour J+1 .. J+N (+ probabilités / confiance en attributs)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crée les entités capteur."""
    # TODO: une entité par jour d'horizon (SensorDeviceClass.ENUM : bleu/blanc/rouge).
    raise NotImplementedError
