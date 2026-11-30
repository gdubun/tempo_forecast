"""Tests du recalage."""

import datetime as dt

import pytest

from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.calibration import (
    HistoryDay,
    best_threshold,
    build_history,
    check_white,
    fit_red,
    predict_red,
)
from custom_components.tempo_forecast.red_channel import RedParams

from .conftest import hourly

R, W, B = TempoColor.RED, TempoColor.WHITE, TempoColor.BLUE


def test_best_threshold_separable():
    fit = best_threshold([(1.0, False), (2.0, False), (5.0, True), (6.0, True)])
    assert fit.errors == 0
    assert fit.threshold == pytest.approx(3.5)
    assert (fit.low, fit.high) == (2.0, 5.0)


def test_best_threshold_with_overlap():
    fit = best_threshold([(1.0, False), (3.0, True), (4.0, False), (6.0, True)])
    assert fit.errors == 1


def test_best_threshold_all_positive():
    fit = best_threshold([(5.0, True), (6.0, True)])
    assert fit.errors == 0
    assert fit.threshold < 5.0


def day(d, color, peak, gap=0.0, **kw) -> HistoryDay:
    defaults = {
        "net_consumption_mw": 50000.0,
        "renewable_estimated": False,
        "drawn_before": 0,
        "red_eligible": True,
        "clearing": False,
        "white_candidate": color is not R,
        "white_threshold_mw": 48000.0,
    }
    defaults.update(kw)
    return HistoryDay(day=d, color=color, peak_residual_mw=peak, guide_gap=gap, **defaults)


def test_fit_red_recovers_threshold():
    history = [
        day(dt.date(2026, 11, 2 + i), R if peak > 67000 else B, peak)
        for i, peak in enumerate([60000, 62000, 68000, 64000, 69000, 66000, 70000])
    ]
    fit = fit_red(history)
    assert fit.errors == 0
    assert 66000 < fit.base_mw < 68000
    assert fit.reds == 3
    assert 11 in fit.per_month
    params = RedParams(
        base_threshold_mw={11: fit.base_mw}, lambda1=fit.lambda1, lambda2=fit.lambda2
    )
    assert all(predict_red(h, params) == (h.color is R) for h in history)


def test_fit_red_uses_guide_gap():
    # Même pointe : rouge quand on est en retard sur la courbe guide, pas en avance.
    history = [
        day(dt.date(2027, 1, 4), R, 68000, gap=-3),
        day(dt.date(2027, 1, 5), B, 68000, gap=3),
        day(dt.date(2027, 1, 6), R, 72000, gap=0),
        day(dt.date(2027, 1, 7), B, 64000, gap=0),
    ]
    fit = fit_red(history)
    assert fit.errors == 0
    assert fit.lambda1 + fit.lambda2 > 0


def test_fit_red_ignores_ineligible_and_clearing():
    history = [
        day(dt.date(2026, 11, 2), R, 50000, clearing=True),
        day(dt.date(2026, 11, 7), B, 90000, red_eligible=False),
        day(dt.date(2026, 11, 3), R, 70000),
        day(dt.date(2026, 11, 4), B, 60000),
    ]
    fit = fit_red(history)
    assert fit.samples == 2
    assert fit.errors == 0


def test_fit_red_without_reds():
    assert fit_red([day(dt.date(2026, 11, 3), B, 60000)]) is None


def test_check_white_offset():
    history = [
        day(dt.date(2026, 11, 2), W, 0, net_consumption_mw=52000),
        day(dt.date(2026, 11, 3), B, 0, net_consumption_mw=51000),  # règle : blanc → erreur
        day(dt.date(2026, 11, 4), B, 0, net_consumption_mw=47000),
    ]
    check = check_white(history)
    assert (check.samples, check.whites, check.errors) == (3, 1, 1)
    assert check.errors_with_offset == 0
    assert 3000 < check.best_offset_mw < 4000


def test_build_history():
    start, end = dt.date(2026, 11, 2), dt.date(2026, 11, 5)
    calendar = {start + dt.timedelta(days=i): c for i, c in enumerate([R, W, B])}
    cons = hourly(dt.date(2026, 11, 1), 6, lambda ts: 70000)
    ren = hourly(dt.date(2026, 11, 1), 6, lambda ts: 5000)
    history = build_history(calendar, cons, ren, start, end)
    assert [h.color for h in history] == [R, W, B]
    assert history[0].peak_residual_mw == 65000
    assert history[1].drawn_before == 1
    assert not history[0].renewable_estimated
    assert not history[0].white_candidate
    assert history[1].white_candidate


def test_lambdas_stay_at_default_when_not_needed():
    from custom_components.tempo_forecast.const import DEFAULT_RED_LAMBDA1, DEFAULT_RED_LAMBDA2

    history = [
        day(dt.date(2026, 11, 2 + i), R if peak > 67000 else B, peak, gap=0.5)
        for i, peak in enumerate([60000, 62000, 68000, 64000, 69000])
    ]
    fit = fit_red(history)
    assert (fit.lambda1, fit.lambda2) == (DEFAULT_RED_LAMBDA1, DEFAULT_RED_LAMBDA2)


def test_recommended_thresholds_scale_default_profile():
    from custom_components.tempo_forecast.calibration import RedFit, recommended_thresholds

    fit = RedFit(
        base_mw=66000, lambda1=0.01, lambda2=0.002, errors=0, samples=10, reds=2,
        margin=0.01, per_month={11: 66000},
    )  # fmt: skip
    from custom_components.tempo_forecast.const import DEFAULT_RED_BASE_THRESHOLD_MW as DEF

    rec = recommended_thresholds(fit)
    assert rec[11] == 66000
    assert rec[12] == pytest.approx(DEF[12] * 66000 / DEF[11])
    assert rec[3] == pytest.approx(DEF[3] * 66000 / DEF[11])
