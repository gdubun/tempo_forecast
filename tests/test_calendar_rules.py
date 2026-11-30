"""Tests des règles calendaires Tempo."""

import datetime as dt

import pytest

from custom_components.tempo_forecast.calendar_rules import (
    TempoColor,
    blue_days_in_tempo_year,
    easter_sunday,
    is_color_allowed,
    is_french_public_holiday,
    is_red_calendar_eligible,
    red_eligible_days_left_in_month,
    tempo_day_index,
    tempo_year_start,
)

D = dt.date


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2024, D(2024, 3, 31)),
        (2025, D(2025, 4, 20)),
        (2026, D(2026, 4, 5)),
        (2027, D(2027, 3, 28)),
        (2028, D(2028, 4, 16)),
    ],
)
def test_easter(year, expected):
    assert easter_sunday(year) == expected


@pytest.mark.parametrize(
    "day",
    [
        D(2027, 1, 1),
        D(2027, 3, 29),
        D(2027, 5, 6),
        D(2027, 5, 17),
        D(2026, 11, 11),
        D(2026, 12, 25),
        D(2028, 4, 17),
    ],
)
def test_public_holidays(day):
    assert is_french_public_holiday(day)


def test_not_holiday():
    assert not is_french_public_holiday(D(2026, 12, 24))
    assert not is_french_public_holiday(D(2027, 3, 28))  # dimanche de Pâques non compté


def test_tempo_year_bounds():
    assert tempo_year_start(D(2026, 9, 1)) == D(2026, 9, 1)
    assert tempo_year_start(D(2026, 8, 31)) == D(2025, 9, 1)
    assert tempo_year_start(D(2027, 1, 15)) == D(2026, 9, 1)
    assert tempo_day_index(D(2026, 9, 1)) == 1
    assert tempo_day_index(D(2026, 11, 1)) == 62
    assert tempo_day_index(D(2027, 8, 31)) == 365


def test_blue_days_leap_year():
    assert blue_days_in_tempo_year(D(2026, 10, 1)) == 300
    assert blue_days_in_tempo_year(D(2027, 10, 1)) == 301  # contient le 29/02/2028


@pytest.mark.parametrize(
    ("day", "eligible"),
    [
        (D(2026, 12, 1), True),  # mardi
        (D(2026, 12, 5), False),  # samedi
        (D(2026, 12, 6), False),  # dimanche
        (D(2026, 12, 24), False),
        (D(2026, 12, 31), False),
        (D(2026, 12, 25), False),
        (D(2026, 11, 11), False),
        (D(2026, 10, 30), False),  # octobre
        (D(2027, 3, 31), True),
        (D(2027, 4, 1), False),
    ],
)
def test_red_calendar_eligibility(day, eligible):
    assert is_red_calendar_eligible(day) is eligible


def test_white_never_sunday():
    assert not is_color_allowed(TempoColor.WHITE, D(2026, 12, 6))
    assert is_color_allowed(TempoColor.WHITE, D(2026, 12, 5))
    assert is_color_allowed(TempoColor.WHITE, D(2026, 12, 25))  # férié autorisé (hypothèse)
    assert is_color_allowed(TempoColor.BLUE, D(2026, 12, 6))


def test_red_eligible_days_left_in_month():
    # Décembre 2026 : 23 jours ouvrés - 25/12 - 24/12 - 31/12 = 20
    assert red_eligible_days_left_in_month(D(2026, 12, 1)) == 20
    assert red_eligible_days_left_in_month(D(2026, 12, 30)) == 1
    assert red_eligible_days_left_in_month(D(2026, 12, 31)) == 0
