"""Canal rouge : heuristique de l'algorithme PP (docs/algo.md §3). Python pur.

Les tables de seuils RTE n'étant pas publiées, le seuil est une valeur de base
mensuelle (à calibrer) corrigée par le ressort de la courbe guide (§3.2 étape 2).
Le tunnel mensuel (§3.3) impose plafond et apurement.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .calendar_rules import (
    RED_MONTHS,
    is_french_public_holiday,
    is_red_calendar_eligible,
    red_eligible_days_left_in_month,
)
from .const import (
    DEFAULT_RED_BASE_THRESHOLD_MW,
    DEFAULT_RED_J2_MARGIN,
    DEFAULT_RED_LAMBDA1,
    DEFAULT_RED_LAMBDA2,
    RED_DAYS_PER_YEAR,
    RED_TUNNEL,
)


@dataclass(frozen=True, slots=True)
class RedParams:
    """Paramètres de l'heuristique rouge."""

    base_threshold_mw: dict[int, float] = field(
        default_factory=lambda: dict(DEFAULT_RED_BASE_THRESHOLD_MW)
    )
    lambda1: float = DEFAULT_RED_LAMBDA1
    lambda2: float = DEFAULT_RED_LAMBDA2
    j2_margin: float = DEFAULT_RED_J2_MARGIN
    max_consecutive: int | None = None


def _previous_month_end(day: dt.date) -> dt.date:
    return day.replace(day=1) - dt.timedelta(days=1)


def tunnel_at_month_end(day: dt.date) -> tuple[int, int, int]:
    """(min, guide, max) cumulés à la fin du mois de ``day`` (0 avant novembre)."""
    if day.month in RED_TUNNEL:
        return RED_TUNNEL[day.month]
    if 4 <= day.month <= 8:
        return RED_TUNNEL[3]
    return (0, 0, 0)  # septembre, octobre


def guide_curve(day: dt.date) -> float:
    """S_guide(j) : cumul cible de jours PP *avant* ``day``.

    Interpolation linéaire dans le mois, au prorata des jours éligibles écoulés.
    """
    start_guide = tunnel_at_month_end(_previous_month_end(day))[1]
    end_guide = tunnel_at_month_end(day)[1]
    if day.month not in RED_TUNNEL:
        return float(start_guide)
    total = red_eligible_days_left_in_month(day.replace(day=1))
    if total == 0:
        return float(end_guide)
    elapsed = total - red_eligible_days_left_in_month(day)
    return start_guide + (end_guide - start_guide) * elapsed / total


def month_ceiling_reached(day: dt.date, drawn: int) -> bool:
    """Le plafond du tunnel pour le mois de ``day`` est-il atteint ?"""
    return drawn >= tunnel_at_month_end(day)[2]


def clearing_required(day: dt.date, drawn: int) -> bool:
    """Apurement : faut-il tirer ``day`` pour atteindre le minimum du mois ?"""
    if not is_red_calendar_eligible(day):
        return False
    missing = tunnel_at_month_end(day)[0] - drawn
    return missing > 0 and red_eligible_days_left_in_month(day) <= missing


MONTH_NAMES = {
    1: "janvier", 2: "février", 3: "mars", 4: "avril", 5: "mai", 6: "juin",
    7: "juillet", 8: "août", 9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre",
}  # fmt: skip


def red_blocker(
    day: dt.date,
    drawn: int,
    consecutive_reds_before: int = 0,
    params: RedParams | None = None,
) -> str | None:
    """Raison pour laquelle le jour ne peut pas être rouge (§3.1), ou None s'il le peut."""
    params = params or RedParams()
    if day.month not in RED_MONTHS:
        return "hors saison rouge (novembre-mars)"
    if day.weekday() == 5:
        return "samedi"
    if day.weekday() == 6:
        return "dimanche"
    if is_french_public_holiday(day):
        return "jour férié"
    if day.month == 12 and day.day in (24, 31):
        return f"{day.day} décembre"
    if drawn >= RED_DAYS_PER_YEAR:
        return "stock rouge épuisé"
    if month_ceiling_reached(day, drawn):
        ceiling = tunnel_at_month_end(day)[2]
        return f"plafond du tunnel de {MONTH_NAMES[day.month]} atteint ({ceiling} rouges)"
    if params.max_consecutive is not None and consecutive_reds_before >= params.max_consecutive:
        return f"{consecutive_reds_before} rouges consécutifs"
    return None


def is_red_eligible(
    day: dt.date,
    drawn: int,
    consecutive_reds_before: int = 0,
    params: RedParams | None = None,
) -> bool:
    """Éligibilité complète au rouge (§3.1) : calendrier, stock, plafond du tunnel."""
    return red_blocker(day, drawn, consecutive_reds_before, params) is None


def red_threshold_mw(
    day: dt.date,
    drawn: int,
    horizon: int = 1,
    params: RedParams | None = None,
) -> float:
    """Seuil ajusté sur la pointe de consommation résiduelle (MW)."""
    params = params or RedParams()
    base = params.base_threshold_mw.get(day.month)
    if base is None:
        return float("inf")
    gap = drawn - guide_curve(day)
    sign = (gap > 0) - (gap < 0)
    threshold = base * (1 + params.lambda1 * gap + params.lambda2 * sign * gap * gap)
    if horizon >= 2:
        threshold *= 1 + params.j2_margin
    return threshold
