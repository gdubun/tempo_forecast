"""Règles calendaires Tempo (Python pur, sans Home Assistant).

Référence : année Tempo du 1er septembre au 31 août ; jours rouges uniquement
de novembre à mars, hors samedi/dimanche et jours fériés ; pas de jour blanc
le dimanche. À revalider contre les règles RTE en vigueur.
"""

from __future__ import annotations

import datetime as dt
from enum import StrEnum


class TempoColor(StrEnum):
    """Couleurs Tempo."""

    BLUE = "bleu"
    WHITE = "blanc"
    RED = "rouge"


def tempo_year_start(day: dt.date) -> dt.date:
    """Premier jour de l'année Tempo contenant ``day``."""
    raise NotImplementedError


def is_french_public_holiday(day: dt.date) -> bool:
    """Jour férié en France métropolitaine."""
    raise NotImplementedError


def is_color_allowed(color: TempoColor, day: dt.date) -> bool:
    """La couleur peut-elle être attribuée à ce jour ?"""
    raise NotImplementedError
