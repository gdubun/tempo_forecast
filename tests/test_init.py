"""Tests d'intégration Home Assistant : setup, capteurs, erreurs, diagnostics."""

import json
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.tempo_forecast import const
from custom_components.tempo_forecast.api import RteApiError, RteAuthError

MANIFEST = Path(__file__).parents[1] / "custom_components" / "tempo_forecast" / "manifest.json"


def test_manifest_domain_matches_const() -> None:
    assert json.loads(MANIFEST.read_text())["domain"] == const.DOMAIN


@pytest.fixture(autouse=True)
def frozen_time(freezer):
    freezer.move_to("2026-11-30T12:00:00+01:00")


async def test_setup_and_sensors(hass, config_entry, mock_client):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    j1 = hass.states.get("sensor.tempo_forecast_forecast_d_1")
    assert j1 is not None
    assert j1.state == "rouge"
    assert j1.attributes["date"] == "2026-12-01"
    assert j1.attributes["method"] == "threshold"
    j2 = hass.states.get("sensor.tempo_forecast_forecast_d_2")
    assert j2.state == "bleu"
    assert j2.attributes["red_remaining_after"] == 21

    assert hass.states.get("sensor.tempo_forecast_today_s_color").state == "blanc"
    assert hass.states.get("sensor.tempo_forecast_tomorrow_s_color").state == "unknown"
    assert hass.states.get("sensor.tempo_forecast_red_days_remaining").state == "22"
    assert hass.states.get("sensor.tempo_forecast_white_days_remaining").state == "42"

    assert j1.attributes["reliability"] == "high"
    assert j1.attributes["confidence_pct"] == 100
    assert j1.attributes["confidence_note"].startswith("Rouge quasi certain (100 %).")
    assert "cn_norm" not in j1.attributes
    assert "seuil_br" not in j1.attributes
    for offset in range(1, 7):
        assert hass.states.get(f"sensor.tempo_forecast_confidence_d_{offset}") is not None
    conf = hass.states.get("sensor.tempo_forecast_confidence_d_1")
    assert conf.state == "100"
    assert conf.attributes["unit_of_measurement"] == "%"
    assert conf.attributes["color"] == "rouge"
    assert conf.attributes["note"] == j1.attributes["confidence_note"]
    assert conf.attributes["summary"] == j1.attributes["confidence_summary"]
    assert conf.attributes["summary"] == "Rouge quasi certain (100 %)"
    assert hass.states.get("sensor.tempo_forecast_forecast_d_3").attributes["reliability"] == "low"

    next_red = hass.states.get("sensor.tempo_forecast_next_forecast_red_day")
    assert next_red.state == "2026-12-01"
    assert next_red.attributes["days_until"] == 1
    assert set(next_red.attributes["red_probabilities"]) == {f"2026-12-0{i}" for i in range(1, 7)}

    ecowatt = hass.states.get("sensor.tempo_forecast_ecowatt")
    assert ecowatt.state == "orange"
    assert ecowatt.attributes["2026-12-01"] == "vert"

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_ecowatt_kept_when_rate_limited(hass, config_entry, mock_client):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    mock_client.async_get_ecowatt.side_effect = RteApiError("429")
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.tempo_forecast_ecowatt").state == "orange"
    assert config_entry.runtime_data.data.warnings


async def test_no_red_forecast(hass, config_entry, mock_client):
    mock_client.async_get_consumption_short_term.return_value = {}
    mock_client.async_get_consumption_weekly.return_value = {}
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.tempo_forecast_next_forecast_red_day").state == "unknown"


async def test_auth_error_starts_reauth(hass, config_entry, mock_client):
    mock_client.async_get_tempo_calendar.side_effect = RteAuthError("nope")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_api_error_retries(hass, config_entry, mock_client):
    mock_client.async_get_consumption_short_term.side_effect = RteApiError("down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_optional_source_failure_is_tolerated(hass, config_entry, mock_client):
    mock_client.async_get_ecowatt.side_effect = RteApiError("429")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data.data.warnings


async def test_diagnostics_redacts_credentials(hass, hass_client, config_entry, mock_client):
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    diag = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    text = json.dumps(diag)
    assert "my-secret" not in text
    assert diag["forecasts"][0]["color"] == "rouge"
