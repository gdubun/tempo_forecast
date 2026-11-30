"""Non-régression sur de vraies réponses RTE (relevées le 30/11/2026 à 11h56)."""

import datetime as dt
import json
from pathlib import Path

from custom_components.tempo_forecast.aggregation import (
    build_day_inputs,
    merge_consumption,
    stock_from_calendar,
)
from custom_components.tempo_forecast.api import (
    parse_generation,
    parse_short_term,
    parse_tempo_calendar,
    parse_weekly,
)
from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.forecast import Method, compute_forecast

REAL = Path(__file__).parent / "fixtures" / "real_2026-11-30"
TODAY = dt.date(2026, 11, 30)


def load(name: str) -> dict:
    return json.loads((REAL / f"{name}.json").read_text())


def test_real_generation_only_covers_today():
    renewable = parse_generation(load("generation_forecast"))
    assert {ts.date() for ts in renewable} == {TODAY}
    assert len(renewable) == 24


def test_real_consumption_covers_horizon():
    consumption = merge_consumption(
        parse_short_term(load("short_term")), parse_weekly(load("weekly_forecasts"))
    )
    days = {ts.date() for ts in consumption}
    assert all(TODAY + dt.timedelta(days=i) in days for i in range(10))


def test_real_end_to_end():
    calendar = parse_tempo_calendar(load("tempo_calendar"))
    assert calendar[TODAY] is TempoColor.RED
    stock = stock_from_calendar(calendar, TODAY + dt.timedelta(days=1))
    assert (stock.red, stock.white, stock.blue) == (20, 37, 217)

    inputs = build_day_inputs(
        TODAY,
        6,
        merge_consumption(
            parse_short_term(load("short_term")), parse_weekly(load("weekly_forecasts"))
        ),
        parse_generation(load("generation_forecast")),
        official=calendar,
    )
    assert all(i.peak_residual_mw is not None and i.net_consumption_mw for i in inputs)
    assert all(i.renewable_estimated for i in inputs)

    result = compute_forecast(inputs, stock)
    assert result[0].method is Method.OFFICIAL
    assert result[5].method is Method.SUNDAY
