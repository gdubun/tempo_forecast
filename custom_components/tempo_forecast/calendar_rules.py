"""Règles calendaires Tempo (Python pur, sans Home Assistant).

Voir docs/algo.md §1 et §3.1 :
- année Tempo du 1er septembre au 31 août ;
- rouge : 1er novembre → 31 mars, jours ouvrés (lun-ven), hors jours fériés
  nationaux, hors 24 et 31 décembre ;
- blanc : jamais le dimanche ;
- dimanche toujours bleu.
"""

from __future__ import annotations

import datetime as dt
from enum import StrEnum
from functools import cache

from .const import RED_DAYS_PER_YEAR, WHITE_DAYS_PER_YEAR

RED_MONTHS = frozenset({11, 12, 1, 2, 3})


class TempoColor(StrEnum):
    """Couleurs Tempo."""

    BLUE = "bleu"
    WHITE = "blanc"
    RED = "rouge"


def tempo_year_start(day: dt.date) -> dt.date:
    """Premier jour (1er septembre) de l'année Tempo contenant ``day``."""
    year = day.year if day.month >= 9 else day.year - 1
    return dt.date(year, 9, 1)


def tempo_year_end(day: dt.date) -> dt.date:
    """Dernier jour (31 août) de l'année Tempo contenant ``day``."""
    return dt.date(tempo_year_start(day).year + 1, 8, 31)


def tempo_day_index(day: dt.date) -> int:
    """Numéro du jour dans l'année Tempo (1 = 1er septembre)."""
    return (day - tempo_year_start(day)).days + 1


def easter_sunday(year: int) -> dt.date:
    """Dimanche de Pâques (calendrier grégorien, algorithme de Meeus/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


@cache
def french_public_holidays(year: int) -> frozenset[dt.date]:
    """Jours fériés nationaux (France métropolitaine) pour une année civile."""
    easter = easter_sunday(year)
    return frozenset(
        {
            dt.date(year, 1, 1),
            easter + dt.timedelta(days=1),  # lundi de Pâques
            dt.date(year, 5, 1),
            dt.date(year, 5, 8),
            easter + dt.timedelta(days=39),  # Ascension
            easter + dt.timedelta(days=50),  # lundi de Pentecôte
            dt.date(year, 7, 14),
            dt.date(year, 8, 15),
            dt.date(year, 11, 1),
            dt.date(year, 11, 11),
            dt.date(year, 12, 25),
        }
    )


def is_french_public_holiday(day: dt.date) -> bool:
    """Jour férié national en France métropolitaine."""
    return day in french_public_holidays(day.year)


def is_red_calendar_eligible(day: dt.date) -> bool:
    """Le jour peut-il, d'après le seul calendrier, être rouge (§3.1, points 1 à 4) ?

    Les conditions de stock et de tunnel sont traitées dans ``red_channel``.
    """
    if day.month not in RED_MONTHS:
        return False
    if day.weekday() >= 5:
        return False
    if is_french_public_holiday(day):
        return False
    return not (day.month == 12 and day.day in (24, 31))


def is_white_allowed(day: dt.date) -> bool:
    """Le jour peut-il être blanc ? (jamais le dimanche)."""
    return day.weekday() != 6


def is_color_allowed(color: TempoColor, day: dt.date) -> bool:
    """La couleur peut-elle être attribuée à ce jour (contraintes calendaires) ?"""
    if color is TempoColor.RED:
        return is_red_calendar_eligible(day)
    if color is TempoColor.WHITE:
        return is_white_allowed(day)
    return True


def red_eligible_days_left_in_month(day: dt.date) -> int:
    """Nombre de jours éligibles au rouge de ``day`` (inclus) à la fin du mois."""
    count = 0
    current = day
    while current.month == day.month:
        if is_red_calendar_eligible(current):
            count += 1
        current += dt.timedelta(days=1)
    return count


def blue_days_in_tempo_year(day: dt.date) -> int:
    """Nombre de jours bleus de l'année Tempo contenant ``day`` (300, ou 301 si 29 février)."""
    length = (tempo_year_end(day) - tempo_year_start(day)).days + 1
    return length - RED_DAYS_PER_YEAR - WHITE_DAYS_PER_YEAR
