"""Scénarios de prévision."""

import datetime as dt

import pytest

from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.forecast import (
    DayInputs,
    Method,
    TempoStock,
    compute_forecast,
)

D = dt.date
R, W, B = TempoColor.RED, TempoColor.WHITE, TempoColor.BLUE

HIGH_PEAK, LOW_PEAK = 82000.0, 60000.0
HIGH_CN, LOW_CN = 60000.0, 40000.0


def days(start: dt.date, n: int, **kwargs) -> list[DayInputs]:
    return [DayInputs(day=start + dt.timedelta(days=i), horizon=i + 1, **kwargs) for i in range(n)]


def colors(result) -> list[TempoColor]:
    return [fc.color for fc in result]


def test_cold_week_in_january():
    stock = TempoStock(red=16, white=30, blue=150)
    # Lundi 11 → dimanche 17 janvier 2027
    result = compute_forecast(
        days(D(2027, 1, 11), 7, peak_residual_mw=HIGH_PEAK, net_consumption_mw=HIGH_CN), stock
    )
    assert colors(result) == [R, R, R, R, R, W, B]
    assert result[4].red_remaining == 11
    assert result[5].white_remaining == 29
    assert result[6].method is Method.SUNDAY


def test_mild_week_is_blue():
    stock = TempoStock(red=16, white=30, blue=150)
    result = compute_forecast(
        days(D(2027, 1, 11), 6, peak_residual_mw=LOW_PEAK, net_consumption_mw=LOW_CN), stock
    )
    assert colors(result) == [B] * 6
    assert all(fc.method is Method.THRESHOLD for fc in result)


def test_red_stock_exhausted_falls_back_to_white():
    stock = TempoStock(red=0, white=5, blue=100)
    result = compute_forecast(
        days(D(2027, 3, 1), 1, peak_residual_mw=HIGH_PEAK, net_consumption_mw=HIGH_CN), stock
    )
    assert colors(result) == [W]
    assert result[0].probabilities[R] == 0


def test_white_stock_exhausted():
    stock = TempoStock(red=0, white=0, blue=100)
    result = compute_forecast(
        days(D(2027, 3, 6), 1, peak_residual_mw=HIGH_PEAK, net_consumption_mw=HIGH_CN), stock
    )
    assert colors(result) == [B]


def test_december_ceiling_limits_reds():
    # 5 rouges tirés avant le 14/12 : un seul possible en décembre (plafond 6)
    stock = TempoStock(red=17, white=40, blue=200)
    result = compute_forecast(
        days(D(2026, 12, 14), 3, peak_residual_mw=HIGH_PEAK, net_consumption_mw=HIGH_CN), stock
    )
    assert colors(result) == [R, W, W]


def test_ecowatt_forces_red():
    stock = TempoStock(red=20, white=40, blue=200)
    inputs = [
        DayInputs(
            day=D(2026, 12, 2),
            horizon=1,
            peak_residual_mw=LOW_PEAK,
            net_consumption_mw=LOW_CN,
            ecowatt_level=3,
        )
    ]
    [fc] = compute_forecast(inputs, stock)
    assert fc.color is R
    assert fc.method is Method.ECOWATT
    assert fc.confidence == 1


def test_ecowatt_ignored_on_saturday():
    stock = TempoStock(red=20, white=40, blue=200)
    inputs = [DayInputs(D(2026, 12, 5), 1, LOW_PEAK, LOW_CN, ecowatt_level=3)]
    assert colors(compute_forecast(inputs, stock)) == [B]


def test_official_color_used_and_consumed():
    stock = TempoStock(red=10, white=20, blue=100)
    inputs = [
        DayInputs(D(2027, 1, 12), 1, LOW_PEAK, LOW_CN, official_color=R),
        DayInputs(D(2027, 1, 13), 2, LOW_PEAK, LOW_CN),
    ]
    result = compute_forecast(inputs, stock)
    assert result[0].method is Method.OFFICIAL
    assert result[0].red_remaining == 9
    assert result[1].red_remaining == 9


def test_clearing_on_december_30():
    stock = TempoStock(red=17, white=40, blue=200)  # 5 tirés, minimum de décembre = 6
    inputs = [DayInputs(D(2026, 12, 30), 1, LOW_PEAK, LOW_CN)]
    [fc] = compute_forecast(inputs, stock)
    assert fc.color is R
    assert fc.method is Method.CLEARING


def test_missing_data():
    stock = TempoStock(red=16, white=30, blue=150)
    [fc] = compute_forecast([DayInputs(D(2027, 1, 12), 5)], stock)
    assert fc.method is Method.NO_DATA
    assert fc.probabilities is None
    assert fc.confidence is None


def test_missing_peak_outside_red_season_is_ok():
    stock = TempoStock(red=22, white=43, blue=300)
    # Seuil blanc du 06/10 ≈ 59,6 GW : CN nettement au-dessus pour un blanc franc.
    [fc] = compute_forecast([DayInputs(D(2026, 10, 6), 1, None, 70000.0)], stock)
    assert fc.method is Method.THRESHOLD
    assert fc.color is W


@pytest.mark.parametrize("peak", [LOW_PEAK, 71000.0, 72500.0, HIGH_PEAK])
def test_probabilities_sum_to_one(peak):
    stock = TempoStock(red=16, white=30, blue=150)
    [fc] = compute_forecast([DayInputs(D(2027, 1, 12), 3, peak, 52000.0)], stock)
    assert sum(fc.probabilities.values()) == pytest.approx(1)
    assert 0 <= fc.confidence <= 1


def test_uncertainty_grows_with_horizon():
    stock = TempoStock(red=16, white=30, blue=150)
    near = compute_forecast([DayInputs(D(2027, 1, 12), 1, 73000.0, LOW_CN)], stock)[0]
    far = compute_forecast([DayInputs(D(2027, 1, 12), 6, 73000.0, LOW_CN)], stock)[0]
    assert near.probabilities[R] > far.probabilities[R] > 0.5


def test_consecutive_limit_option():
    from custom_components.tempo_forecast.red_channel import RedParams

    stock = TempoStock(red=16, white=30, blue=150, consecutive_reds=4)
    params = RedParams(max_consecutive=5)
    result = compute_forecast(
        days(D(2027, 1, 11), 2, peak_residual_mw=HIGH_PEAK, net_consumption_mw=HIGH_CN),
        stock,
        params,
    )
    assert colors(result) == [R, W]


def test_reliability():
    from custom_components.tempo_forecast.forecast import Reliability

    stock = TempoStock(red=16, white=30, blue=150)
    inputs = [
        DayInputs(D(2027, 1, 11), 1, LOW_PEAK, LOW_CN),
        DayInputs(D(2027, 1, 12), 2, LOW_PEAK, LOW_CN, renewable_estimated=True),
        DayInputs(
            D(2027, 1, 13), 3, LOW_PEAK, LOW_CN,
            renewable_estimated=True, consumption_from_weekly=True,
        ),
        DayInputs(D(2027, 1, 14), 4),
        DayInputs(D(2027, 1, 15), 5, LOW_PEAK, LOW_CN, official_color=B),
    ]  # fmt: skip
    result = compute_forecast(inputs, stock)
    assert [fc.reliability for fc in result] == [
        Reliability.HIGH,
        Reliability.MEDIUM,
        Reliability.LOW,
        Reliability.NONE,
        Reliability.CERTAIN,
    ]


def test_degraded_data_lowers_confidence():
    stock = TempoStock(red=16, white=30, blue=150)
    base = DayInputs(D(2027, 1, 12), 2, 66000.0, LOW_CN)
    clean = compute_forecast([base], stock)[0]
    from dataclasses import replace

    estimated = compute_forecast([replace(base, renewable_estimated=True)], stock)[0]
    both = compute_forecast(
        [replace(base, renewable_estimated=True, consumption_from_weekly=True)], stock
    )[0]
    assert clean.color is estimated.color is both.color is R
    assert clean.confidence_pct > estimated.confidence_pct > both.confidence_pct


def test_confidence_pct_certain_cases():
    stock = TempoStock(red=16, white=30, blue=150)
    result = compute_forecast(
        [
            DayInputs(D(2027, 1, 12), 1, official_color=W),
            DayInputs(D(2027, 1, 17), 6, LOW_PEAK, LOW_CN),
        ],
        stock,
    )
    assert [fc.confidence_pct for fc in result] == [100, 100]
