"""Canal blanc : seuil RTE 2026-2027 en MW (docs/algo.md §4). Python pur."""

from __future__ import annotations

from .const import (
    WHITE_THRESHOLD_A_MW,
    WHITE_THRESHOLD_B_MW_PER_DAY,
    WHITE_THRESHOLD_C_MW_PER_STOCK,
)


def white_threshold_mw(day_index: int, stock_br: int) -> float:
    """Seuil_B(j) = 92 100 − 225·j − 375·Stock_BR (MW de consommation nette)."""
    return (
        WHITE_THRESHOLD_A_MW
        - WHITE_THRESHOLD_B_MW_PER_DAY * day_index
        - WHITE_THRESHOLD_C_MW_PER_STOCK * stock_br
    )
