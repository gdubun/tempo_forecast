"""Fixtures communes."""

import datetime as dt
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tempo_forecast.api import PARIS
from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET, DOMAIN

TODAY = dt.date(2026, 11, 30)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Active le chargement des custom_components dans tous les tests."""
    return


def hourly(start: dt.date, days: int, fn) -> dict[dt.datetime, float]:
    """Série horaire (heure de Paris) sur ``days`` jours."""
    first = dt.datetime.combine(start, dt.time(), PARIS).astimezone(dt.UTC)
    out = {}
    for h in range(days * 24):
        ts = (first + dt.timedelta(hours=h)).astimezone(PARIS)
        out[ts] = fn(ts)
    return out


@pytest.fixture
def config_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Tempo Forecast",
        unique_id="my-id",
        data={CONF_CLIENT_ID: "my-id", CONF_CLIENT_SECRET: "my-secret"},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_client():
    """RteClient simulé : 1er décembre très froid, puis doux."""

    def consumption(ts: dt.datetime) -> float:
        return 90000.0 if ts.date() == dt.date(2026, 12, 1) else 50000.0

    calendar = {TODAY - dt.timedelta(days=i): TempoColor.BLUE for i in range(1, 30)}
    calendar[TODAY] = TempoColor.WHITE
    client = MagicMock()
    client.async_get_tempo_calendar = AsyncMock(return_value=calendar)
    client.async_get_consumption_short_term = AsyncMock(return_value=hourly(TODAY, 3, consumption))
    client.async_get_consumption_weekly = AsyncMock(return_value=hourly(TODAY, 8, consumption))
    client.async_get_renewable_forecast = AsyncMock(return_value=hourly(TODAY, 3, lambda ts: 5000))
    client.async_get_ecowatt = AsyncMock(return_value={TODAY: 2, TODAY + dt.timedelta(days=1): 1})
    with (
        patch("custom_components.tempo_forecast.RteClient", return_value=client),
        patch("custom_components.tempo_forecast.config_flow.RteClient", return_value=client),
    ):
        client.async_get_token = AsyncMock(return_value="token")
        yield client
