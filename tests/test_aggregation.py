"""Tests de l'agrégation séries horaires → entrées journalières."""

import datetime as dt

from custom_components.tempo_forecast.aggregation import (
    build_day_inputs,
    merge_consumption,
    stock_from_calendar,
)
from custom_components.tempo_forecast.api import PARIS
from custom_components.tempo_forecast.calendar_rules import TempoColor

TODAY = dt.date(2026, 11, 30)


def hourly(start: dt.date, days: int, fn) -> dict[dt.datetime, float]:
    first = dt.datetime.combine(start, dt.time(), PARIS).astimezone(dt.UTC)
    out = {}
    for h in range(days * 24):
        ts = (first + dt.timedelta(hours=h)).astimezone(PARIS)
        out[ts] = fn(ts)
    return out


def test_peak_and_net_consumption():
    # conso = 60 000 + 1 000 × heure ; ENR constante 10 000
    cons = hourly(TODAY, 4, lambda ts: 60000 + 1000 * ts.hour)
    ren = hourly(TODAY, 4, lambda ts: 10000)
    inputs = build_day_inputs(TODAY, 2, cons, ren)
    assert [i.horizon for i in inputs] == [1, 2]
    first = inputs[0]
    assert first.day == dt.date(2026, 12, 1)
    assert first.peak_residual_mw == 60000 + 23000 - 10000
    # 6h→6h : heures 6..23 puis 0..5
    expected = (sum(range(6, 24)) + sum(range(6))) / 24
    assert first.net_consumption_mw == 50000 + 1000 * expected
    assert not first.renewable_estimated


def test_renewable_extrapolated_beyond_forecast():
    cons = hourly(TODAY, 8, lambda ts: 70000)
    ren = hourly(TODAY, 2, lambda ts: 5000)
    inputs = build_day_inputs(TODAY, 6, cons, ren)
    assert inputs[0].renewable_estimated  # fenêtre 6h→6h déborde sur le 2 décembre
    assert inputs[3].renewable_estimated
    assert inputs[3].peak_residual_mw == 65000


def test_renewable_fallback_keeps_hourly_shape():
    # ENR publiée pour J seulement : nulle la nuit, 8 000 MW à 13h
    cons = hourly(TODAY, 3, lambda ts: 70000)
    ren = hourly(TODAY, 1, lambda ts: 8000 if ts.hour == 13 else 0)
    first = build_day_inputs(TODAY, 1, cons, ren)[0]
    assert first.renewable_estimated
    assert first.peak_residual_mw == 70000  # la pointe n'est pas réduite par le solaire moyen
    assert first.net_consumption_mw == 70000 - 8000 / 24


def test_missing_consumption_gives_none():
    inputs = build_day_inputs(TODAY, 3, hourly(TODAY, 2, lambda ts: 1.0), {})
    assert inputs[2].peak_residual_mw is None
    assert inputs[2].net_consumption_mw is None


def test_dst_day_is_handled():
    # Passage à l'heure d'été le 28/03/2027 : journée de 23 h
    start = dt.date(2027, 3, 26)
    cons = hourly(start, 4, lambda ts: 70000)
    inputs = build_day_inputs(start, 2, cons, hourly(start, 4, lambda ts: 0))
    assert inputs[1].day == dt.date(2027, 3, 28)
    assert inputs[1].peak_residual_mw == 70000


def test_official_and_ecowatt_attached():
    cons = hourly(TODAY, 3, lambda ts: 70000)
    inputs = build_day_inputs(
        TODAY,
        2,
        cons,
        {},
        ecowatt={dt.date(2026, 12, 2): 3},
        official={dt.date(2026, 12, 1): TempoColor.RED},
    )
    assert inputs[0].official_color is TempoColor.RED
    assert inputs[1].ecowatt_level == 3


def test_merge_consumption_short_term_wins():
    ts = dt.datetime(2026, 12, 1, tzinfo=PARIS)
    assert merge_consumption({ts: 1.0}, {ts: 2.0}) == {ts: 1.0}


def test_stock_from_calendar():
    calendar = {
        dt.date(2026, 8, 31): TempoColor.RED,  # année Tempo précédente
        dt.date(2026, 9, 1): TempoColor.BLUE,
        dt.date(2026, 11, 25): TempoColor.WHITE,
        dt.date(2026, 11, 26): TempoColor.RED,
        dt.date(2026, 11, 27): TempoColor.RED,
        dt.date(2026, 12, 1): TempoColor.RED,  # J+1 : pas compté
    }
    stock = stock_from_calendar(calendar, dt.date(2026, 11, 28))
    assert (stock.red, stock.white, stock.blue) == (20, 42, 299)
    assert stock.consecutive_reds == 2
    assert stock.red_drawn == 2


def test_consumption_from_weekly_flag():
    short = hourly(TODAY, 3, lambda ts: 70000)  # 30/11 → 02/12
    weekly = hourly(TODAY, 6, lambda ts: 71000)
    cons = merge_consumption(short, weekly)
    inputs = build_day_inputs(TODAY, 3, cons, {}, short_term_hours=short.keys())
    # J+1 (fenêtre jusqu'au 02/12 6h) : court terme ; J+2 déborde sur le 03/12 → hebdo
    assert [i.consumption_from_weekly for i in inputs] == [False, True, True]
