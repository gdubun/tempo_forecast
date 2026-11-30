"""Prévision Tempo J+1..J+N (Python pur, sans Home Assistant).

Simulation séquentielle du pseudocode de docs/algo.md §5 : chaque jour prévu
consomme le stock comme le ferait RTE, et influence donc les jours suivants.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, replace
from enum import StrEnum

from .calendar_rules import TempoColor, is_white_allowed, tempo_day_index
from .const import (
    ECOWATT_RED_LEVEL,
    FORECAST_RELATIVE_SIGMA,
    RED_DAYS_PER_YEAR,
    SIGMA_RENEWABLE_ESTIMATED,
    SIGMA_WEEKLY_CONSUMPTION,
)
from .red_channel import (
    RedParams,
    clearing_required,
    guide_curve,
    red_blocker,
    red_threshold_mw,
)
from .white_channel import normalize_net_consumption, white_red_threshold, white_threshold_mw


class Method(StrEnum):
    """Origine de la couleur prévue."""

    OFFICIAL = "official"
    ECOWATT = "ecowatt"
    CLEARING = "apurement"
    THRESHOLD = "threshold"
    SUNDAY = "sunday"
    NO_DATA = "no_data"


class Reliability(StrEnum):
    """Fiabilité des données d'entrée."""

    CERTAIN = "certain"  # couleur publiée, imposée (EcoWatt, apurement) ou dimanche
    HIGH = "high"  # conso court terme + ENR prévue par RTE
    MEDIUM = "medium"  # une des deux extrapolée / hebdomadaire
    LOW = "low"  # les deux
    NONE = "none"  # données manquantes


CERTAIN_METHODS = frozenset({Method.OFFICIAL, Method.ECOWATT, Method.CLEARING, Method.SUNDAY})


@dataclass(frozen=True, slots=True)
class TempoStock:
    """Jours restants dans l'année Tempo, avant le premier jour prévu."""

    red: int
    white: int
    blue: int
    consecutive_reds: int = 0  # rouges consécutifs juste avant le premier jour prévu

    @property
    def red_drawn(self) -> int:
        """S(j) : nombre de jours rouges (PP) déjà tirés."""
        return RED_DAYS_PER_YEAR - self.red

    @property
    def white_red(self) -> int:
        """Stock_BR : blancs + rouges restants."""
        return self.red + self.white

    def consume(self, color: TempoColor) -> TempoStock:
        """Stock après attribution d'une couleur."""
        if color is TempoColor.RED:
            return replace(
                self, red=max(self.red - 1, 0), consecutive_reds=self.consecutive_reds + 1
            )
        if color is TempoColor.WHITE:
            return replace(self, white=max(self.white - 1, 0), consecutive_reds=0)
        return replace(self, blue=max(self.blue - 1, 0), consecutive_reds=0)


@dataclass(frozen=True, slots=True)
class DayInputs:
    """Données d'entrée pour un jour prévu."""

    day: dt.date
    horizon: int  # 1 = J+1
    peak_residual_mw: float | None = None  # max horaire (conso − éolien − PV)
    net_consumption_mw: float | None = None  # moyenne 6h→6h (conso − éolien − PV)
    ecowatt_level: int | None = None  # 1 vert, 2 orange, 3 rouge
    official_color: TempoColor | None = None
    renewable_estimated: bool = False  # ENR extrapolée faute de prévision RTE
    consumption_from_weekly: bool = False  # conso issue de la prévision hebdomadaire


@dataclass(frozen=True, slots=True)
class DayForecast:
    """Prévision pour un jour."""

    day: dt.date
    horizon: int
    color: TempoColor
    method: Method
    probabilities: dict[TempoColor, float] | None
    red_threshold_mw: float | None = None
    white_threshold_mw: float | None = None
    peak_residual_mw: float | None = None
    net_consumption_mw: float | None = None
    cn_norm: float | None = None
    seuil_br: float | None = None
    red_remaining: int | None = None  # après ce jour
    white_remaining: int | None = None  # après ce jour
    renewable_estimated: bool = False
    consumption_from_weekly: bool = False
    red_drawn_before: int | None = None  # S(j) avant ce jour
    guide_gap: float | None = None  # S(j) − S_guide(j)
    red_blocker: str | None = None  # raison pour laquelle le rouge est impossible
    white_blocker: str | None = None  # raison pour laquelle le blanc est impossible
    ecowatt_level: int | None = None

    @property
    def confidence_pct(self) -> int | None:
        """Confiance en % (probabilité de la couleur retenue, qualité des données incluse)."""
        confidence = self.confidence
        return None if confidence is None else round(100 * confidence)

    @property
    def reliability(self) -> Reliability:
        """Fiabilité des données ayant servi à la prévision."""
        if self.method in CERTAIN_METHODS:
            return Reliability.CERTAIN
        if self.method is Method.NO_DATA:
            return Reliability.NONE
        degraded = int(self.renewable_estimated) + int(self.consumption_from_weekly)
        return (Reliability.HIGH, Reliability.MEDIUM, Reliability.LOW)[degraded]

    @property
    def confidence(self) -> float | None:
        """Probabilité de la couleur retenue."""
        if self.probabilities is None:
            return None
        return self.probabilities[self.color]


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def forecast_sigma(
    horizon: int, renewable_estimated: bool = False, consumption_from_weekly: bool = False
) -> float:
    """Erreur relative de prévision : horizon, élargie (en quadrature) si données dégradées."""
    base = FORECAST_RELATIVE_SIGMA.get(horizon, max(FORECAST_RELATIVE_SIGMA.values()))
    extra_ren = SIGMA_RENEWABLE_ESTIMATED if renewable_estimated else 0.0
    extra_weekly = SIGMA_WEEKLY_CONSUMPTION if consumption_from_weekly else 0.0
    return math.sqrt(base**2 + extra_ren**2 + extra_weekly**2)


def _exceed_probability(value: float, threshold: float, sigma: float) -> float:
    """P(valeur réelle > seuil) avec une erreur relative gaussienne."""
    if math.isinf(threshold):
        return 0.0
    scale = sigma * abs(value)
    if scale == 0:
        return 1.0 if value > threshold else 0.0
    return _phi((value - threshold) / scale)


def _certain(color: TempoColor) -> dict[TempoColor, float]:
    return {c: float(c is color) for c in TempoColor}


def _forecast_day(inp: DayInputs, stock: TempoStock, params: RedParams) -> DayForecast:
    base = {
        "day": inp.day,
        "horizon": inp.horizon,
        "peak_residual_mw": inp.peak_residual_mw,
        "net_consumption_mw": inp.net_consumption_mw,
        "renewable_estimated": inp.renewable_estimated,
        "consumption_from_weekly": inp.consumption_from_weekly,
        "ecowatt_level": inp.ecowatt_level,
    }

    if inp.official_color is not None:
        color = inp.official_color
        return DayForecast(
            **base, color=color, method=Method.OFFICIAL, probabilities=_certain(color)
        )

    if inp.day.weekday() == 6:
        return DayForecast(
            **base,
            color=TempoColor.BLUE,
            method=Method.SUNDAY,
            probabilities=_certain(TempoColor.BLUE),
        )

    sigma = forecast_sigma(inp.horizon, inp.renewable_estimated, inp.consumption_from_weekly)

    # --- Canal rouge (PP) ---
    drawn = stock.red_drawn
    blocker = red_blocker(inp.day, drawn, stock.consecutive_reds, params)
    red_ok = blocker is None
    base["red_drawn_before"] = drawn
    base["guide_gap"] = drawn - guide_curve(inp.day)
    base["red_blocker"] = blocker
    red_thr: float | None = None
    p_red = 0.0
    if red_ok:
        if inp.ecowatt_level is not None and inp.ecowatt_level >= ECOWATT_RED_LEVEL:
            return DayForecast(
                **base,
                color=TempoColor.RED,
                method=Method.ECOWATT,
                probabilities=_certain(TempoColor.RED),
            )
        if clearing_required(inp.day, drawn):
            return DayForecast(
                **base,
                color=TempoColor.RED,
                method=Method.CLEARING,
                probabilities=_certain(TempoColor.RED),
            )
        red_thr = red_threshold_mw(inp.day, drawn, inp.horizon, params)
        if inp.peak_residual_mw is not None:
            p_red = _exceed_probability(inp.peak_residual_mw, red_thr, sigma)

    # --- Canal blanc ---
    j = tempo_day_index(inp.day)
    if not is_white_allowed(inp.day):
        white_blocker: str | None = "dimanche"
    elif stock.white <= 0:
        white_blocker = "stock blanc épuisé"
    else:
        white_blocker = None
    white_ok = white_blocker is None
    seuil_br = white_red_threshold(j, stock.white_red)
    white_thr = white_threshold_mw(j, stock.white_red)
    cn_norm = None
    p_white_if_not_red = 0.0
    if inp.net_consumption_mw is not None:
        cn_norm = normalize_net_consumption(inp.net_consumption_mw)
        if white_ok:
            p_white_if_not_red = _exceed_probability(inp.net_consumption_mw, white_thr, sigma)

    details = {
        **base,
        "red_threshold_mw": red_thr,
        "white_threshold_mw": white_thr,
        "cn_norm": cn_norm,
        "seuil_br": seuil_br,
        "white_blocker": white_blocker,
    }

    missing_red = red_ok and inp.peak_residual_mw is None
    if missing_red or inp.net_consumption_mw is None:
        return DayForecast(
            **details, color=TempoColor.BLUE, method=Method.NO_DATA, probabilities=None
        )

    if red_ok and red_thr is not None and inp.peak_residual_mw > red_thr:
        color = TempoColor.RED
    elif white_ok and inp.net_consumption_mw > white_thr:
        color = TempoColor.WHITE
    else:
        color = TempoColor.BLUE

    p_white = (1 - p_red) * p_white_if_not_red
    probabilities = {
        TempoColor.RED: p_red,
        TempoColor.WHITE: p_white,
        TempoColor.BLUE: max(0.0, 1 - p_red - p_white),
    }
    return DayForecast(**details, color=color, method=Method.THRESHOLD, probabilities=probabilities)


def compute_forecast(
    inputs: list[DayInputs],
    stock: TempoStock,
    params: RedParams | None = None,
) -> list[DayForecast]:
    """Calcule la prévision jour par jour, dans l'ordre chronologique."""
    params = params or RedParams()
    results: list[DayForecast] = []
    for inp in sorted(inputs, key=lambda i: i.day):
        fc = _forecast_day(inp, stock, params)
        stock = stock.consume(fc.color)
        results.append(replace(fc, red_remaining=stock.red, white_remaining=stock.white))
    return results
