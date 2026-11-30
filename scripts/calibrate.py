#!/usr/bin/env python3
"""Recale l'heuristique rouge (et contrôle la règle blanche) sur la saison écoulée.

Usage :
    RTE_CLIENT_ID=... RTE_CLIENT_SECRET=... .venv/bin/python scripts/calibrate.py \\
        [--start 2026-11-01] [--end AAAA-MM-JJ] [--kind D-1|REALISED] \\
        [--save DOSSIER] [--load DOSSIER] [--json]

--save enregistre les séries téléchargées (rejouables hors ligne avec --load).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import sys
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.tempo_forecast.api import PARIS, RteClient
from custom_components.tempo_forecast.calendar_rules import TempoColor, tempo_year_start
from custom_components.tempo_forecast.calibration import (
    HistoryDay,
    build_history,
    check_white,
    fit_red,
    predict_red,
    recommended_thresholds,
    red_samples,
)
from custom_components.tempo_forecast.red_channel import RedParams

Series = dict[dt.datetime, float]


async def download(
    start: dt.date, end: dt.date, kind: str
) -> tuple[dict[dt.date, TempoColor], Series, Series]:
    client_id = os.environ.get("RTE_CLIENT_ID")
    client_secret = os.environ.get("RTE_CLIENT_SECRET")
    if not client_id or not client_secret:
        sys.exit("RTE_CLIENT_ID et RTE_CLIENT_SECRET sont requis (ou --load).")
    # Marge d'un jour de chaque côté : fenêtre 6h→6h et changements d'heure.
    lo, hi = start - dt.timedelta(days=1), end + dt.timedelta(days=1)
    async with aiohttp.ClientSession() as session:
        client = RteClient(session, client_id, client_secret)
        calendar = await client.async_get_tempo_calendar(tempo_year_start(start), end)
        print("Calendrier Tempo : OK", file=sys.stderr)
        consumption = await client.async_get_consumption_history(lo, hi, kind)
        print(f"Consommation {kind} : {len(consumption)} heures", file=sys.stderr)
        renewable = await client.async_get_renewable_history(lo, hi)
        print(f"ENR D-1 : {len(renewable)} heures", file=sys.stderr)
    return calendar, consumption, renewable


def save(directory: Path, calendar, consumption: Series, renewable: Series) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "calendar": {d.isoformat(): c.value for d, c in sorted(calendar.items())},
        "consumption": {ts.isoformat(): v for ts, v in sorted(consumption.items())},
        "renewable": {ts.isoformat(): v for ts, v in sorted(renewable.items())},
    }
    path = directory / "history.json"
    path.write_text(json.dumps(payload, indent=1))
    print(f"→ {path}", file=sys.stderr)


def load(directory: Path) -> tuple[dict[dt.date, TempoColor], Series, Series]:
    payload = json.loads((directory / "history.json").read_text())

    def series(raw: dict) -> Series:
        return {dt.datetime.fromisoformat(k).astimezone(PARIS): v for k, v in raw.items()}

    calendar = {dt.date.fromisoformat(k): TempoColor(v) for k, v in payload["calendar"].items()}
    return calendar, series(payload["consumption"]), series(payload["renewable"])


def _fmt(value: float | None, sign: bool = False) -> str:
    if value is None:
        return "—"
    return (f"{value:+,.0f}" if sign else f"{value:,.0f}").replace(",", " ")


def _mark(predicted: bool, actual: bool) -> str:
    if predicted == actual:
        return "ok"
    return "RATÉ" if actual else "FAUX+"


def print_report(history: list[HistoryDay], fitted: RedParams | None) -> None:
    current = RedParams()
    print(
        f"{'jour':<11}{'coul.':<6}{'élig.':<7}{'tirés':>6}{'écart':>7}{'pointe CR':>11}"
        f"{'CN':>9}{'seuil B':>9}  {'défaut':<7}{'recalé':<7}ENR"
    )
    for h in history:
        actual = h.color is TempoColor.RED
        status = "apur." if h.clearing else ("oui" if h.red_eligible else "non")
        now = _mark(predict_red(h, current), actual) if h.red_eligible else ""
        new = _mark(predict_red(h, fitted), actual) if fitted and h.red_eligible else ""
        print(
            f"{h.day.isoformat():<11}{h.color.value:<6}{status:<7}{h.drawn_before:>6}"
            f"{h.guide_gap:>7.1f}{_fmt(h.peak_residual_mw):>11}{_fmt(h.net_consumption_mw):>9}"
            f"{_fmt(h.white_threshold_mw):>9}  {now:<7}{new:<7}"
            f"{'estimée' if h.renewable_estimated else ''}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    tomorrow = dt.datetime.now(PARIS).date() + dt.timedelta(days=1)
    parser.add_argument("--start", type=dt.date.fromisoformat, default=None)
    # Fin exclue ; par défaut demain, pour inclure la couleur du jour déjà publiée.
    parser.add_argument("--end", type=dt.date.fromisoformat, default=tomorrow)
    parser.add_argument("--kind", default="D-1", choices=["D-1", "REALISED"])
    parser.add_argument("--save", type=Path, metavar="DOSSIER")
    parser.add_argument("--load", type=Path, metavar="DOSSIER")
    parser.add_argument("--json", action="store_true", help="résultat en JSON")
    args = parser.parse_args()
    start = args.start or dt.date(tempo_year_start(args.end).year, 11, 1)

    if args.load:
        calendar, consumption, renewable = load(args.load)
    else:
        calendar, consumption, renewable = asyncio.run(download(start, args.end, args.kind))
        if args.save:
            save(args.save, calendar, consumption, renewable)
    if not renewable:
        print(
            "⚠️ Aucune prévision ENR passée : pointes et CN non calculables "
            "(essayer --kind REALISED ne change rien à l'ENR).",
            file=sys.stderr,
        )

    history = build_history(calendar, consumption, renewable, start, args.end)
    fit = fit_red(history)
    fitted = (
        RedParams(
            base_threshold_mw=recommended_thresholds(fit),
            lambda1=fit.lambda1,
            lambda2=fit.lambda2,
        )
        if fit
        else None
    )
    white = check_white(history)
    samples = red_samples(history)
    current_errors = sum(
        predict_red(h, RedParams()) != (h.color is TempoColor.RED) for h in samples
    )

    if args.json:
        print(
            json.dumps(
                {
                    "period": [start.isoformat(), args.end.isoformat()],
                    "days": len(history),
                    "red_samples": len(samples),
                    "current_errors": current_errors,
                    "fit": None
                    if fit is None
                    else {
                        "base_mw": round(fit.base_mw),
                        "per_month": {m: round(v) for m, v in fit.per_month.items()},
                        "recommended": {
                            m: round(v) for m, v in recommended_thresholds(fit).items()
                        },
                        "lambda1": fit.lambda1,
                        "lambda2": fit.lambda2,
                        "errors": fit.errors,
                        "margin": round(fit.margin, 4),
                    },
                    "white": None
                    if white is None
                    else {
                        "samples": white.samples,
                        "whites": white.whites,
                        "errors": white.errors,
                        "best_offset_mw": round(white.best_offset_mw),
                        "errors_with_offset": white.errors_with_offset,
                    },
                },
                indent=2,
            )
        )
        return 0

    print_report(history, fitted)
    print()
    print(
        f"Période {start} → {args.end} : {len(history)} jours, {len(samples)} jours rouge-éligibles"
    )
    print(f"Paramètres actuels : {current_errors} erreur(s) rouge sur {len(samples)}")
    if fit is None:
        print("Recalage rouge impossible (aucun jour rouge exploitable).")
    else:
        print(
            f"Recalage rouge : base {_fmt(fit.base_mw)} MW, λ1 = {fit.lambda1}, λ2 = {fit.lambda2}"
            f" → {fit.errors} erreur(s) sur {fit.samples} ({fit.reds} rouges),"
            f" marge {fit.margin:.1%}"
        )
        for month, value in fit.per_month.items():
            print(f"  seuil recalé mois {month:>2} : {_fmt(value)} MW")
        if fit.reds < 5:
            print(
                "  ⚠️ Peu de jours rouges : valeurs indicatives, à reconfirmer en cours de saison."
            )
        print(
            "Options à saisir dans l'intégration"
            " (mois sans données : profil par défaut remis à l'échelle) :"
        )
        for month in (11, 12, 1, 2, 3):
            print(f"  seuil {month:>2} : {_fmt(fitted.base_threshold_mw[month])}")
        print(f"  λ1 : {fit.lambda1}   λ2 : {fit.lambda2}")
    if white:
        print(
            f"Règle blanche : {white.errors} erreur(s) sur {white.samples} jours"
            f" ({white.whites} blancs) ;"
            f" décalage optimal {_fmt(white.best_offset_mw, sign=True)} MW"
            f" → {white.errors_with_offset} erreur(s)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
