"""Recalage de l'heuristique rouge (et contrôle du blanc) sur l'historique. Python pur.

Principe : pour chaque jour passé de la saison, on reconstitue la pointe de conso
résiduelle et la CN à partir des prévisions D-1, ainsi que l'état du stock et du
tunnel au moment du tirage. Puis :

- rouge : parmi les jours éligibles (hors apurement), on cherche base_mw, λ1 et λ2
  qui séparent au mieux les jours rouges des autres :
  rouge ⇔ pointe / f(écart) > base_mw, avec f(écart) = 1 + λ1·écart + λ2·signe·écart² ;
- blanc : sur les jours non rouges où le blanc est possible, on mesure le taux de
  réussite du seuil blanc RTE 2026-2027 et le décalage (MW) qui l'optimiserait.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from .aggregation import build_day_inputs, stock_from_calendar
from .calendar_rules import TempoColor, is_white_allowed, tempo_day_index
from .const import DEFAULT_RED_BASE_THRESHOLD_MW, DEFAULT_RED_LAMBDA1, DEFAULT_RED_LAMBDA2
from .red_channel import RedParams, clearing_required, guide_curve, is_red_eligible
from .white_channel import white_threshold_mw

DEFAULT_LAMBDA1_GRID = tuple(i / 1000 for i in range(0, 51, 2))  # 0 → 0,05
DEFAULT_LAMBDA2_GRID = tuple(i / 10000 for i in range(0, 101, 5))  # 0 → 0,01
MIN_FACTOR = 0.1


@dataclass(frozen=True, slots=True)
class HistoryDay:
    """Un jour passé, reconstitué tel que RTE pouvait le voir la veille."""

    day: dt.date
    color: TempoColor
    peak_residual_mw: float | None
    net_consumption_mw: float | None
    renewable_estimated: bool
    drawn_before: int
    guide_gap: float
    red_eligible: bool
    clearing: bool
    white_candidate: bool
    white_threshold_mw: float


def build_history(
    calendar: Mapping[dt.date, TempoColor],
    consumption: Mapping[dt.datetime, float],
    renewable: Mapping[dt.datetime, float],
    start: dt.date,
    end: dt.date,
) -> list[HistoryDay]:
    """Jours de ``start`` (inclus) à ``end`` (exclu) ayant une couleur officielle."""
    n_days = (end - start).days
    inputs = build_day_inputs(start - dt.timedelta(days=1), n_days, consumption, renewable)
    history: list[HistoryDay] = []
    for inp in inputs:
        color = calendar.get(inp.day)
        if color is None:
            continue
        stock = stock_from_calendar(calendar, inp.day)
        drawn = stock.red_drawn
        red_ok = is_red_eligible(inp.day, drawn, stock.consecutive_reds, RedParams())
        history.append(
            HistoryDay(
                day=inp.day,
                color=color,
                peak_residual_mw=inp.peak_residual_mw,
                net_consumption_mw=inp.net_consumption_mw,
                renewable_estimated=inp.renewable_estimated,
                drawn_before=drawn,
                guide_gap=drawn - guide_curve(inp.day),
                red_eligible=red_ok,
                clearing=red_ok and clearing_required(inp.day, drawn),
                white_candidate=(
                    color is not TempoColor.RED and stock.white > 0 and is_white_allowed(inp.day)
                ),
                white_threshold_mw=white_threshold_mw(tempo_day_index(inp.day), stock.white_red),
            )
        )
    return history


@dataclass(frozen=True, slots=True)
class ThresholdFit:
    """Meilleur seuil 1D : erreurs, et intervalle de seuils équivalents."""

    threshold: float
    errors: int
    low: float
    high: float

    @property
    def margin(self) -> float:
        """Largeur relative de l'intervalle optimal (robustesse)."""
        return (self.high - self.low) / self.threshold if self.threshold else 0.0


def best_threshold(samples: Iterable[tuple[float, bool]]) -> ThresholdFit | None:
    """Seuil t minimisant #(positif et x ≤ t) + #(négatif et x > t).

    Le seuil retenu est le milieu de l'intervalle optimal le plus large.
    """
    points = sorted(samples)
    if not points:
        return None
    n_pos = sum(1 for _, positive in points if positive)
    # Seuil sous le plus petit point : tous classés positifs.
    best: ThresholdFit | None = None
    errors = len(points) - n_pos  # négatifs au-dessus du seuil
    candidates = [(points[0][0] - 1.0, errors, points[0][0])]
    for i, (x, positive) in enumerate(points):
        errors += 1 if positive else -1
        upper = points[i + 1][0] if i + 1 < len(points) else x + 1.0
        if upper > x:
            candidates.append((x, errors, upper))
    for low, err, high in candidates:
        fit = ThresholdFit(threshold=(low + high) / 2, errors=err, low=low, high=high)
        if best is None or (err, -(high - low)) < (best.errors, -(best.high - best.low)):
            best = fit
    return best


def _factor(gap: float, lambda1: float, lambda2: float) -> float:
    sign = (gap > 0) - (gap < 0)
    return max(1 + lambda1 * gap + lambda2 * sign * gap * gap, MIN_FACTOR)


def red_samples(history: Iterable[HistoryDay]) -> list[HistoryDay]:
    """Jours utilisables pour le rouge : éligibles, hors apurement, pointe connue."""
    return [
        h for h in history if h.red_eligible and not h.clearing and h.peak_residual_mw is not None
    ]


@dataclass(frozen=True, slots=True)
class RedFit:
    """Résultat du recalage rouge."""

    base_mw: float
    lambda1: float
    lambda2: float
    errors: int
    samples: int
    reds: int
    margin: float
    per_month: dict[int, float]


def fit_red(
    history: Sequence[HistoryDay],
    lambda1_grid: Iterable[float] = DEFAULT_LAMBDA1_GRID,
    lambda2_grid: Iterable[float] = DEFAULT_LAMBDA2_GRID,
) -> RedFit | None:
    """Ajuste base_mw (commun), λ1, λ2, puis un seuil par mois si les données le permettent.

    À erreurs égales, on garde les λ les plus proches des valeurs par défaut (ils sont
    mal identifiés tant qu'il y a peu de jours rouges), puis l'intervalle le plus large.
    """
    samples = red_samples(history)
    if not samples or not any(h.color is TempoColor.RED for h in samples):
        return None
    lambda2_grid = tuple(lambda2_grid)
    best: tuple[tuple[float, ...], float, float, ThresholdFit] | None = None
    for l1 in lambda1_grid:
        for l2 in lambda2_grid:
            fit = best_threshold(
                (h.peak_residual_mw / _factor(h.guide_gap, l1, l2), h.color is TempoColor.RED)
                for h in samples
            )
            if fit is None:
                continue
            distance = (
                abs(l1 - DEFAULT_RED_LAMBDA1) / DEFAULT_RED_LAMBDA1
                + abs(l2 - DEFAULT_RED_LAMBDA2) / DEFAULT_RED_LAMBDA2
            )
            key = (fit.errors, round(distance, 6), -fit.margin)
            if best is None or key < best[0]:
                best = (key, l1, l2, fit)
    assert best is not None
    _, l1, l2, fit = best

    per_month: dict[int, float] = {}
    for month in sorted({h.day.month for h in samples}):
        month_samples = [h for h in samples if h.day.month == month]
        labels = {h.color is TempoColor.RED for h in month_samples}
        if labels != {True, False}:
            continue  # il faut des rouges et des non-rouges pour borner le seuil
        month_fit = best_threshold(
            (h.peak_residual_mw / _factor(h.guide_gap, l1, l2), h.color is TempoColor.RED)
            for h in month_samples
        )
        if month_fit is not None:
            per_month[month] = month_fit.threshold

    return RedFit(
        base_mw=fit.threshold,
        lambda1=l1,
        lambda2=l2,
        errors=fit.errors,
        samples=len(samples),
        reds=sum(1 for h in samples if h.color is TempoColor.RED),
        margin=fit.margin,
        per_month=per_month,
    )


def predict_red(h: HistoryDay, params: RedParams) -> bool:
    """Le jour aurait-il été prévu rouge avec ces paramètres (horizon J-1) ?"""
    if not h.red_eligible or h.peak_residual_mw is None:
        return False
    if h.clearing:
        return True
    base = params.base_threshold_mw.get(h.day.month)
    if base is None:
        return False
    return h.peak_residual_mw > base * _factor(h.guide_gap, params.lambda1, params.lambda2)


@dataclass(frozen=True, slots=True)
class WhiteCheck:
    """Contrôle du seuil blanc RTE 2026-2027."""

    samples: int
    whites: int
    errors: int
    best_offset_mw: float
    errors_with_offset: int


def check_white(history: Iterable[HistoryDay]) -> WhiteCheck | None:
    """Réussite de « CN > seuil blanc » et décalage optimal (seuil + offset)."""
    samples = [h for h in history if h.white_candidate and h.net_consumption_mw is not None]
    if not samples:
        return None
    margins = [
        (h.net_consumption_mw - h.white_threshold_mw, h.color is TempoColor.WHITE) for h in samples
    ]
    errors = sum(1 for m, white in margins if (m > 0) != white)
    fit = best_threshold(margins)
    assert fit is not None
    return WhiteCheck(
        samples=len(samples),
        whites=sum(1 for _, white in margins if white),
        errors=errors,
        best_offset_mw=fit.threshold,
        errors_with_offset=fit.errors,
    )


def recommended_thresholds(fit: RedFit) -> dict[int, float]:
    """Seuils mensuels à saisir : valeur recalée si le mois a des données, sinon profil
    par défaut remis à l'échelle du recalage commun."""
    fitted_months = [m for m in DEFAULT_RED_BASE_THRESHOLD_MW if m in fit.per_month] or list(
        DEFAULT_RED_BASE_THRESHOLD_MW
    )
    default_ref = sum(DEFAULT_RED_BASE_THRESHOLD_MW[m] for m in fitted_months) / len(fitted_months)
    scale = fit.base_mw / default_ref
    return {
        month: fit.per_month.get(month, default * scale)
        for month, default in DEFAULT_RED_BASE_THRESHOLD_MW.items()
    }
