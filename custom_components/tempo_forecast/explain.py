"""Note explicative en français de la confiance d'une prévision. Python pur."""

from __future__ import annotations

from .calendar_rules import TempoColor
from .forecast import DayForecast, Method
from .red_channel import MONTH_NAMES, tunnel_at_month_end

COLOR_NAMES = {TempoColor.BLUE: "bleu", TempoColor.WHITE: "blanc", TempoColor.RED: "rouge"}
ECOWATT_NAMES = {2: "orange", 3: "rouge"}
ALTERNATIVE_MIN_PROBABILITY = 0.15
GUIDE_GAP_MENTION = 1.0
FAR_HORIZON = 4


def _gw(mw: float) -> str:
    """66 012 MW → « 66,0 GW »."""
    return f"{mw / 1000:.1f}".replace(".", ",") + " GW"


def _days(value: float) -> str:
    return f"{value:+.1f}".replace(".", ",") + " j"


def _qualifier(pct: int) -> str:
    if pct >= 90:
        return "quasi certain"
    if pct >= 75:
        return "très probable"
    if pct >= 60:
        return "probable"
    if pct >= 45:
        return "incertain"
    return "très incertain"


def _position(value: float, threshold: float) -> str:
    gap = abs(value - threshold)
    side = "au-dessus du" if value > threshold else "sous le"
    return f"{_gw(gap)} {side}"


def _special_case(fc: DayForecast) -> str | None:
    if fc.method is Method.OFFICIAL:
        return "Couleur officielle publiée par RTE."
    if fc.method is Method.SUNDAY:
        return "Dimanche : toujours bleu."
    if fc.method is Method.ECOWATT:
        level = ECOWATT_NAMES.get(fc.ecowatt_level or 0, "orange ou rouge")
        return f"Rouge imposé par un signal EcoWatt {level}."
    if fc.method is Method.CLEARING:
        minimum = tunnel_at_month_end(fc.day)[0]
        missing = minimum - (fc.red_drawn_before or 0)
        return (
            f"Rouge d'apurement : le tunnel impose au moins {minimum} rouges"
            f" fin {MONTH_NAMES[fc.day.month]}, il en manque {missing}."
        )
    if fc.method is Method.NO_DATA:
        return "Prévision impossible : consommation prévue indisponible."
    return None


def _red_sentences(fc: DayForecast) -> list[str]:
    if fc.red_blocker is not None:
        return [f"Rouge impossible : {fc.red_blocker}."]
    if fc.peak_residual_mw is None or fc.red_threshold_mw is None:
        return []
    sentences = [
        f"Pointe résiduelle prévue {_gw(fc.peak_residual_mw)},"
        f" {_position(fc.peak_residual_mw, fc.red_threshold_mw)}"
        f" seuil rouge ({_gw(fc.red_threshold_mw)})."
    ]
    gap = fc.guide_gap
    if gap is not None and abs(gap) >= GUIDE_GAP_MENTION:
        if gap > 0:
            sentences.append(f"Tirages en avance sur la courbe guide ({_days(gap)}), seuil relevé.")
        else:
            sentences.append(
                f"Tirages en retard sur la courbe guide ({_days(gap)}), seuil abaissé."
            )
    return sentences


def _white_sentences(fc: DayForecast) -> list[str]:
    if fc.color is TempoColor.RED:
        return []
    if fc.white_blocker is not None:
        return [f"Blanc impossible : {fc.white_blocker}."]
    if fc.net_consumption_mw is None or fc.white_threshold_mw is None:
        return []
    return [
        f"Consommation nette {_gw(fc.net_consumption_mw)},"
        f" {_position(fc.net_consumption_mw, fc.white_threshold_mw)}"
        f" seuil blanc ({_gw(fc.white_threshold_mw)})."
    ]


def _alternative(fc: DayForecast) -> list[str]:
    others = sorted(
        ((p, c) for c, p in (fc.probabilities or {}).items() if c is not fc.color),
        key=lambda item: item[0],
        reverse=True,
    )
    if not others or others[0][0] < ALTERNATIVE_MIN_PROBABILITY:
        return []
    probability, color = others[0]
    return [f"{COLOR_NAMES[color].capitalize()} reste possible ({round(100 * probability)} %)."]


def _data_sentences(fc: DayForecast) -> list[str]:
    sentences = []
    if fc.renewable_estimated:
        sentences.append(
            "Éolien et solaire estimés (prévision RTE pas encore publiée, d'habitude vers 16h)."
        )
    if fc.consumption_from_weekly:
        sentences.append("Consommation issue de la prévision hebdomadaire, moins précise.")
    if fc.horizon >= FAR_HORIZON:
        sentences.append(f"Échéance lointaine (J+{fc.horizon}).")
    return sentences


def confidence_note(fc: DayForecast) -> str:
    """Explique en français la couleur prévue et son niveau de confiance."""
    special = _special_case(fc)
    if special is not None:
        return special
    pct = fc.confidence_pct or 0
    sentences = [f"{COLOR_NAMES[fc.color].capitalize()} {_qualifier(pct)} ({pct} %)."]
    sentences += _red_sentences(fc)
    sentences += _white_sentences(fc)
    sentences += _alternative(fc)
    sentences += _data_sentences(fc)
    return " ".join(sentences)


SHORT_SPECIAL_CASES = {
    Method.OFFICIAL: "Officiel RTE",
    Method.SUNDAY: "Dimanche, toujours bleu",
    Method.ECOWATT: "Rouge imposé (EcoWatt)",
    Method.CLEARING: "Rouge d'apurement (tunnel)",
    Method.NO_DATA: "Données manquantes",
}


def confidence_summary(fc: DayForecast) -> str:
    """Version courte de la note (≈ 60 caractères), pour un affichage compact.

    Ex. : « Blanc très probable (76 %), rouge 24 % · données estimées ».
    """
    special = SHORT_SPECIAL_CASES.get(fc.method)
    if special is not None:
        return special
    pct = fc.confidence_pct or 0
    text = f"{COLOR_NAMES[fc.color].capitalize()} {_qualifier(pct)} ({pct} %)"
    alternative = sorted(
        ((p, c) for c, p in (fc.probabilities or {}).items() if c is not fc.color),
        key=lambda item: item[0],
        reverse=True,
    )
    if alternative and alternative[0][0] >= ALTERNATIVE_MIN_PROBABILITY:
        probability, color = alternative[0]
        text += f", {COLOR_NAMES[color]} {round(100 * probability)} %"
    if fc.renewable_estimated or fc.consumption_from_weekly:
        text += " · données estimées"
    elif fc.horizon >= FAR_HORIZON:
        text += " · échéance lointaine"
    return text
