"""Tests des canaux blanc et rouge."""

import datetime as dt

import pytest

from custom_components.tempo_forecast.const import DEFAULT_RED_BASE_THRESHOLD_MW
from custom_components.tempo_forecast.red_channel import (
    RedParams,
    clearing_required,
    guide_curve,
    is_red_eligible,
    month_ceiling_reached,
    red_threshold_mw,
    tunnel_at_month_end,
)
from custom_components.tempo_forecast.white_channel import white_threshold_mw

D = dt.date
JAN = DEFAULT_RED_BASE_THRESHOLD_MW[1]


# --- Blanc -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("day_index", "stock_br", "expected"),
    [
        (1, 65, 67500),  # 1er septembre
        (62, 65, 53775),  # 1er novembre
        (123, 40, 49425),  # 1er janvier
        (212, 10, 40650),  # 31 mars
    ],
)
def test_white_threshold_2627(day_index, stock_br, expected):
    """Ordres de grandeur du tableau docs/algo.md §4.2 (92 100 − 225·j − 375·Stock)."""
    assert white_threshold_mw(day_index, stock_br) == pytest.approx(expected)


def test_white_threshold_decreases_with_time_and_stock():
    assert white_threshold_mw(101, 60) == pytest.approx(white_threshold_mw(100, 60) - 225)
    assert white_threshold_mw(100, 61) == pytest.approx(white_threshold_mw(100, 60) - 375)


# --- Rouge : tunnel --------------------------------------------------------


def test_tunnel_bounds():
    assert tunnel_at_month_end(D(2026, 10, 15)) == (0, 0, 0)
    assert tunnel_at_month_end(D(2026, 12, 15)) == (6, 6, 6)
    assert tunnel_at_month_end(D(2027, 5, 15)) == (22, 22, 22)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (D(2026, 11, 2), 0.0),
        (D(2026, 12, 1), 1.0),
        (D(2026, 12, 31), 6.0),
        (D(2027, 1, 4), 6.0),
        (D(2027, 4, 1), 22.0),
    ],
)
def test_guide_curve(day, expected):
    assert guide_curve(day) == pytest.approx(expected)


def test_guide_curve_is_monotonic_over_season():
    day, prev = D(2026, 11, 1), -1.0
    while day <= D(2027, 3, 31):
        value = guide_curve(day)
        assert value >= prev
        prev = value
        day += dt.timedelta(days=1)


def test_ceiling():
    assert month_ceiling_reached(D(2026, 11, 20), 3)
    assert not month_ceiling_reached(D(2026, 11, 20), 2)
    assert month_ceiling_reached(D(2026, 12, 10), 6)


@pytest.mark.parametrize(
    ("day", "drawn", "required"),
    [
        (D(2026, 12, 30), 5, True),
        (D(2026, 12, 30), 6, False),
        (D(2026, 12, 29), 4, True),
        (D(2026, 12, 28), 4, False),
        (D(2026, 12, 31), 5, False),  # 31/12 jamais éligible
        (D(2026, 11, 30), 0, False),  # minimum novembre = 0
    ],
)
def test_clearing(day, drawn, required):
    assert clearing_required(day, drawn) is required


def test_red_eligibility():
    assert is_red_eligible(D(2026, 12, 1), 1)
    assert not is_red_eligible(D(2026, 12, 1), 6)  # plafond de décembre
    assert not is_red_eligible(D(2027, 3, 1), 22)  # stock épuisé
    assert not is_red_eligible(D(2026, 12, 5), 1)  # samedi
    params = RedParams(max_consecutive=5)
    assert not is_red_eligible(D(2027, 1, 11), 8, consecutive_reds_before=5, params=params)
    assert is_red_eligible(D(2027, 1, 11), 8, consecutive_reds_before=5)


# --- Rouge : seuil ---------------------------------------------------------


def test_red_threshold_on_guide():
    assert red_threshold_mw(D(2027, 1, 4), 6) == pytest.approx(JAN)


def test_red_threshold_spring():
    ahead = red_threshold_mw(D(2027, 1, 4), 9)
    behind = red_threshold_mw(D(2027, 1, 4), 3)
    assert ahead == pytest.approx(JAN * (1 + 0.03 + 0.018))
    assert behind == pytest.approx(JAN * (1 - 0.03 - 0.018))


def test_red_threshold_j2_margin():
    assert red_threshold_mw(D(2027, 1, 4), 6, horizon=2) == pytest.approx(JAN * 1.002)


def test_red_threshold_out_of_season():
    assert red_threshold_mw(D(2026, 10, 5), 0) == float("inf")


@pytest.mark.parametrize(
    ("day", "drawn", "consecutive", "max_consecutive", "reason"),
    [
        (D(2026, 10, 6), 0, 0, None, "hors saison rouge (novembre-mars)"),
        (D(2026, 12, 5), 1, 0, None, "samedi"),
        (D(2026, 12, 6), 1, 0, None, "dimanche"),
        (D(2026, 12, 25), 1, 0, None, "jour férié"),
        (D(2026, 12, 24), 1, 0, None, "24 décembre"),
        (D(2026, 12, 31), 1, 0, None, "31 décembre"),
        (D(2027, 3, 1), 22, 0, None, "stock rouge épuisé"),
        (D(2026, 11, 20), 3, 0, None, "plafond du tunnel de novembre atteint (3 rouges)"),
        (D(2027, 1, 11), 8, 5, 5, "5 rouges consécutifs"),
        (D(2027, 1, 11), 8, 5, None, None),
    ],
)
def test_red_blocker(day, drawn, consecutive, max_consecutive, reason):
    from custom_components.tempo_forecast.red_channel import red_blocker

    params = RedParams(max_consecutive=max_consecutive)
    assert red_blocker(day, drawn, consecutive, params) == reason
