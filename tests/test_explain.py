"""Tests des notes explicatives de confiance."""

import datetime as dt

from custom_components.tempo_forecast.calendar_rules import TempoColor
from custom_components.tempo_forecast.explain import confidence_note, confidence_summary
from custom_components.tempo_forecast.forecast import DayInputs, TempoStock, compute_forecast

D = dt.date
STOCK = TempoStock(red=16, white=30, blue=150)  # 6 rouges tirés


def note_for(inp: DayInputs, stock: TempoStock = STOCK):
    [fc] = compute_forecast([inp], stock)
    return fc, confidence_note(fc)


def test_official():
    _, note = note_for(DayInputs(D(2027, 1, 12), 1, official_color=TempoColor.RED))
    assert note == "Couleur officielle publiée par RTE."


def test_sunday():
    _, note = note_for(DayInputs(D(2027, 1, 17), 2, 80000, 60000))
    assert note == "Dimanche : toujours bleu."


def test_ecowatt():
    _, note = note_for(DayInputs(D(2027, 1, 12), 1, 50000, 45000, ecowatt_level=3))
    assert note == "Rouge imposé par un signal EcoWatt rouge."


def test_clearing():
    stock = TempoStock(red=17, white=40, blue=200)  # 5 tirés, minimum décembre = 6
    _, note = note_for(DayInputs(D(2026, 12, 30), 1, 50000, 45000), stock)
    assert note == (
        "Rouge d'apurement : le tunnel impose au moins 6 rouges fin décembre, il en manque 1."
    )


def test_no_data():
    fc, note = note_for(DayInputs(D(2027, 1, 12), 3))
    assert fc.confidence_pct is None
    assert note == "Prévision impossible : consommation prévue indisponible."


def test_red_above_threshold_and_guide_curve():
    fc, note = note_for(DayInputs(D(2027, 1, 12), 1, 82000, 60000))
    assert fc.color is TempoColor.RED
    assert note.startswith(f"Rouge quasi certain ({fc.confidence_pct} %).")
    assert "Pointe résiduelle prévue 82,0 GW" in note
    assert "au-dessus du seuil rouge" in note
    assert "Tirages en retard sur la courbe guide (-3,0 j), seuil abaissé." in note
    assert "seuil blanc" not in note  # inutile quand rouge


def test_white_with_close_red():
    # Seuil rouge du 12/01/2027 ≈ 64,2 GW (en retard sur la courbe guide)
    fc, note = note_for(DayInputs(D(2027, 1, 12), 2, 63500, 60000))
    assert fc.color is TempoColor.WHITE
    assert "sous le seuil rouge" in note
    assert "au-dessus du seuil blanc" in note
    assert "Rouge reste possible (" in note


def test_saturday():
    _, note = note_for(DayInputs(D(2026, 12, 5), 1, 80000, 60000))
    assert "Rouge impossible : samedi." in note
    assert note.startswith("Blanc ")


def test_december_ceiling():
    _, note = note_for(DayInputs(D(2026, 12, 15), 1, 80000, 60000))
    assert "Rouge impossible : plafond du tunnel de décembre atteint (6 rouges)." in note


def test_stocks_exhausted():
    stock = TempoStock(red=0, white=0, blue=100)
    fc, note = note_for(DayInputs(D(2027, 3, 2), 1, 80000, 60000), stock)
    assert fc.color is TempoColor.BLUE
    assert "Rouge impossible : stock rouge épuisé." in note
    assert "Blanc impossible : stock blanc épuisé." in note
    assert fc.confidence_pct == 100


def test_degraded_data_and_far_horizon():
    _, note = note_for(
        DayInputs(
            D(2027, 1, 14), 5, 55000, 45000,
            renewable_estimated=True, consumption_from_weekly=True,
        )
    )  # fmt: skip
    assert "Éolien et solaire estimés" in note
    assert "prévision hebdomadaire" in note
    assert "Échéance lointaine (J+5)." in note


def test_qualifiers():
    # Pointe à peine au-dessus du seuil rouge (≈ 63,5 GW) à J+6 : pile ou face
    fc, note = note_for(DayInputs(D(2027, 1, 13), 6, 63800, 45000))
    assert fc.confidence_pct < 60
    assert "incertain (" in note


def summary_for(inp: DayInputs, stock: TempoStock = STOCK) -> str:
    [fc] = compute_forecast([inp], stock)
    return confidence_summary(fc)


def test_summary_special_cases():
    assert summary_for(DayInputs(D(2027, 1, 12), 1, official_color=TempoColor.RED)) == (
        "Officiel RTE"
    )
    assert summary_for(DayInputs(D(2027, 1, 17), 2, 80000, 60000)) == "Dimanche, toujours bleu"
    assert summary_for(DayInputs(D(2027, 1, 12), 3)) == "Données manquantes"


def test_summary_with_alternative_and_degraded_data():
    summary = summary_for(DayInputs(D(2027, 1, 12), 2, 63500, 60000, renewable_estimated=True))
    assert summary.startswith("Blanc ")
    assert ", rouge " in summary
    assert summary.endswith(" · données estimées")
    assert len(summary) <= 80


def test_summary_clear_case():
    assert summary_for(DayInputs(D(2027, 1, 12), 1, 82000, 60000)) == (
        "Rouge quasi certain (100 %)"
    )
    assert summary_for(DayInputs(D(2027, 1, 14), 5, 82000, 60000)).endswith(" · échéance lointaine")
