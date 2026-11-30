"""Canal blanc : algorithme historique RTE (docs/algo.md §4). Python pur."""

from __future__ import annotations

from .const import (
    WHITE_CN_MEAN_MW,
    WHITE_CN_STD_MW,
    WHITE_SEUIL_A,
    WHITE_SEUIL_B_PER_DAY,
    WHITE_SEUIL_C_PER_STOCK,
)


def normalize_net_consumption(cn_mw: float) -> float:
    """CN_norm = (CN − 46050) / 2160."""
    return (cn_mw - WHITE_CN_MEAN_MW) / WHITE_CN_STD_MW


def white_red_threshold(day_index: int, stock_br: int) -> float:
    """Seuil_BR(j) = 4,00 − 0,015·j − 0,026·Stock_BR (en unités normalisées)."""
    return WHITE_SEUIL_A - WHITE_SEUIL_B_PER_DAY * day_index - WHITE_SEUIL_C_PER_STOCK * stock_br


def white_threshold_mw(day_index: int, stock_br: int) -> float:
    """Seuil_BR exprimé en MW de consommation nette."""
    return WHITE_CN_MEAN_MW + WHITE_CN_STD_MW * white_red_threshold(day_index, stock_br)
