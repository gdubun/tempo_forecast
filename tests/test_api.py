"""Tests du parsing et du client RTE."""

import datetime as dt
import json
from pathlib import Path

import pytest

from custom_components.tempo_forecast.api import (
    PARIS,
    RteApiError,
    RteAuthError,
    RteClient,
    parse_ecowatt,
    parse_generation,
    parse_short_term,
    parse_tempo_calendar,
    parse_weekly,
)
from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.const import (
    RTE_CONSUMPTION_SHORT_TERM_URL,
    RTE_ECOWATT_URL,
    RTE_TEMPO_CALENDAR_URL,
    RTE_TOKEN_URL,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def at(day: int, hour: int) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, tzinfo=PARIS)


def test_parse_short_term_prefers_latest_forecast():
    series = parse_short_term(load("short_term.json"))
    assert series == {at(1, 0): 61000, at(1, 1): 58000, at(1, 2): 57000}


def test_parse_weekly_latest_block_wins():
    assert parse_weekly(load("weekly_forecasts.json")) == {at(2, 0): 68500}


def test_parse_generation_sums_renewables_only():
    assert parse_generation(load("generation_forecast.json")) == {
        at(1, 0): 9000,
        at(1, 1): 10100,
    }


def test_parse_tempo_calendar():
    assert parse_tempo_calendar(load("tempo_calendar.json")) == {
        dt.date(2026, 11, 30): TempoColor.BLUE,
        dt.date(2026, 12, 1): TempoColor.WHITE,
        dt.date(2026, 12, 2): TempoColor.RED,
    }


def test_parse_ecowatt():
    assert parse_ecowatt(load("ecowatt.json")) == {
        dt.date(2026, 12, 1): 1,
        dt.date(2026, 12, 2): 2,
    }


def test_parsers_tolerate_garbage():
    assert parse_short_term({"short_term": [{"values": [{"start_date": "x", "value": "?"}]}]}) == {}
    assert parse_generation({}) == {}
    assert parse_tempo_calendar({"tempo_like_calendars": None}) == {}


@pytest.fixture
async def session(aioclient_mock, hass):
    client_session = aioclient_mock.create_session(hass.loop)
    yield client_session
    await client_session.close()


async def test_client_token_is_cached(aioclient_mock, session):
    aioclient_mock.post(RTE_TOKEN_URL, json=load("token.json"))
    aioclient_mock.get(RTE_CONSUMPTION_SHORT_TERM_URL, json=load("short_term.json"))
    aioclient_mock.get(RTE_ECOWATT_URL, json=load("ecowatt.json"))
    client = RteClient(session, "id", "secret")

    assert len(await client.async_get_consumption_short_term()) == 3
    await client.async_get_ecowatt()
    await client.async_get_ecowatt()  # servi depuis le cache

    calls = [str(call[1]) for call in aioclient_mock.mock_calls]
    assert calls.count(RTE_TOKEN_URL) == 1
    assert calls.count(RTE_ECOWATT_URL) == 1


async def test_client_tempo_calendar(aioclient_mock, session):
    aioclient_mock.post(RTE_TOKEN_URL, json=load("token.json"))
    aioclient_mock.get(RTE_TEMPO_CALENDAR_URL, json=load("tempo_calendar.json"))
    client = RteClient(session, "id", "secret")
    calendar = await client.async_get_tempo_calendar(dt.date(2026, 9, 1), dt.date(2026, 12, 3))
    assert calendar[dt.date(2026, 12, 2)] is TempoColor.RED


async def test_client_bad_credentials(aioclient_mock, session):
    aioclient_mock.post(RTE_TOKEN_URL, status=401)
    with pytest.raises(RteAuthError):
        await RteClient(session, "id", "bad").async_get_token()


async def test_client_http_error(aioclient_mock, session):
    aioclient_mock.post(RTE_TOKEN_URL, json=load("token.json"))
    aioclient_mock.get(RTE_ECOWATT_URL, status=429, text="too many requests")
    with pytest.raises(RteApiError):
        await RteClient(session, "id", "secret").async_get_ecowatt()
