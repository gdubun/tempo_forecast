"""Algorithme de prévision Tempo (Python pur, sans Home Assistant).

Le nouvel algorithme RTE reste à implémenter : voir docs/algorithme.md.
L'ancienne version est conservée pour référence dans docs/legacy/.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .calendar_rules import TempoColor


@dataclass(frozen=True, slots=True)
class TempoStock:
    """Jours restants dans l'année Tempo en cours."""

    red: int
    white: int
    blue: int


@dataclass(frozen=True, slots=True)
class DayInputs:
    """Données d'entrée pour un jour (MW, moyennes journalières)."""

    day: dt.date
    consumption: float | None
    renewable_generation: float | None


@dataclass(frozen=True, slots=True)
class DayForecast:
    """Prévision pour un jour."""

    day: dt.date
    color: TempoColor
    probabilities: dict[TempoColor, float] = field(default_factory=dict)
    confidence: float | None = None


def compute_forecast(
    today: dt.date,
    inputs: list[DayInputs],
    stock: TempoStock,
    known_tomorrow: TempoColor | None = None,
) -> list[DayForecast]:
    """Calcule la prévision J+1 .. J+N."""
    raise NotImplementedError
