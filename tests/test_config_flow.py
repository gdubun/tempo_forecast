"""Tests du config flow et de l'options flow."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tempo_forecast.api import RteApiError, RteAuthError
from custom_components.tempo_forecast.const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_MAX_CONSECUTIVE_RED,
    CONF_RED_BASE_THRESHOLD,
    CONF_RED_LAMBDA1,
    CONF_RED_LAMBDA2,
    DEFAULT_RED_BASE_THRESHOLD_MW,
    DOMAIN,
)
from custom_components.tempo_forecast.coordinator import red_params_from_options

CREDS = {CONF_CLIENT_ID: "id", CONF_CLIENT_SECRET: "secret"}


async def test_user_flow_success(hass, mock_client):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == CREDS


async def test_user_flow_errors(hass, mock_client):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    mock_client.async_get_token.side_effect = RteAuthError("bad")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["errors"] == {"base": "invalid_auth"}
    mock_client.async_get_token.side_effect = RteApiError("down")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["errors"] == {"base": "cannot_connect"}
    mock_client.async_get_token.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_flow(hass, config_entry, mock_client):
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "threshold_nov": 70000,
            "threshold_dec": 71000,
            "threshold_jan": 72000,
            "threshold_feb": 73000,
            "threshold_mar": 74000,
            CONF_RED_LAMBDA1: 0.02,
            CONF_RED_LAMBDA2: 0.001,
            CONF_MAX_CONSECUTIVE_RED: 5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_RED_BASE_THRESHOLD]["12"] == 71000
    params = red_params_from_options(dict(config_entry.options))
    assert params.base_threshold_mw[2] == 73000
    assert params.lambda1 == 0.02
    assert params.max_consecutive == 5


def test_default_params():
    params = red_params_from_options({})
    assert params.max_consecutive is None
    assert params.base_threshold_mw[1] == DEFAULT_RED_BASE_THRESHOLD_MW[1]
