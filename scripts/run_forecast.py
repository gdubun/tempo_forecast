#!/usr/bin/env python3
"""Calcule la prévision Tempo hors Home Assistant (contrôle et calibration).

Usage :
    RTE_CLIENT_ID=... RTE_CLIENT_SECRET=... .venv/bin/python scripts/run_forecast.py \
        [--json] [--dump DOSSIER]

--dump enregistre les réponses brutes de l'API (une par endpoint) dans DOSSIER
et affiche la couverture horaire de chaque série de production / consommation.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import sys
from itertools import pairwise
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.tempo_forecast.aggregation import (
    build_day_inputs,
    merge_consumption,
    stock_from_calendar,
)
from custom_components.tempo_forecast.api import PARIS, RteApiError, RteClient, _as_list, _parse_ts
from custom_components.tempo_forecast.calendar_rules import tempo_year_start
from custom_components.tempo_forecast.const import (
    FORECAST_HORIZON_DAYS,
    RTE_CONSUMPTION_SHORT_TERM_URL,
    RTE_CONSUMPTION_WEEKLY_URL,
    RTE_ECOWATT_URL,
    RTE_GENERATION_FORECAST_URL,
    RTE_TEMPO_CALENDAR_URL,
)
from custom_components.tempo_forecast.explain import confidence_note, confidence_summary
from custom_components.tempo_forecast.forecast import compute_forecast

DUMP_NAMES = {
    RTE_CONSUMPTION_SHORT_TERM_URL: "short_term.json",
    RTE_CONSUMPTION_WEEKLY_URL: "weekly_forecasts.json",
    RTE_GENERATION_FORECAST_URL: "generation_forecast.json",
    RTE_TEMPO_CALENDAR_URL: "tempo_calendar.json",
    RTE_ECOWATT_URL: "ecowatt.json",
}
SERIES_KEYS = {
    RTE_CONSUMPTION_SHORT_TERM_URL: "short_term",
    RTE_CONSUMPTION_WEEKLY_URL: "weekly_forecasts",
    RTE_GENERATION_FORECAST_URL: "forecasts",
}


def _coverage(blocks: list) -> list[str]:
    """Une ligne par bloc : type, filière, nb de valeurs, pas de temps, début → fin."""
    lines = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        stamps = sorted(
            ts
            for v in _as_list(block.get("values"))
            if isinstance(v, dict) and (ts := _parse_ts(v.get("start_date")))
        )
        steps = sorted({int((b - a).total_seconds() // 60) for a, b in pairwise(stamps)})
        span = f"{stamps[0]:%d/%m %H:%M} → {stamps[-1]:%d/%m %H:%M}" if stamps else "—"
        label = " ".join(
            str(block[k]) for k in ("type", "production_type", "sub_type") if block.get(k)
        )
        lines.append(
            f"  {label or '(bloc)':<40} {len(stamps):>5} val.  pas {steps or '—'} min  {span}"
        )
    return lines


def dump(raw: dict, directory: Path) -> None:
    """Écrit les réponses brutes et affiche leur couverture."""
    directory.mkdir(parents=True, exist_ok=True)
    for url, data in raw.items():
        path = directory / DUMP_NAMES.get(url, url.rsplit("/", 1)[-1] + ".json")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        print(f"→ {path}", file=sys.stderr)
        if url in SERIES_KEYS:
            for line in _coverage(_as_list(data.get(SERIES_KEYS[url]))):
                print(line, file=sys.stderr)
    print(file=sys.stderr)


def _fmt(value: float | None, digits: int = 0) -> str:
    return "—" if value is None else f"{value:,.{digits}f}".replace(",", " ")


async def main(as_json: bool, dump_dir: Path | None) -> int:
    client_id = os.environ.get("RTE_CLIENT_ID")
    client_secret = os.environ.get("RTE_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("RTE_CLIENT_ID et RTE_CLIENT_SECRET sont requis.", file=sys.stderr)
        return 2

    today = dt.datetime.now(PARIS).date()
    async with aiohttp.ClientSession() as session:
        client = RteClient(session, client_id, client_secret)
        if dump_dir is not None:
            client.raw_responses = {}
        calendar = await client.async_get_tempo_calendar(
            tempo_year_start(today), today + dt.timedelta(days=2)
        )
        short_term = await client.async_get_consumption_short_term()
        weekly = await client.async_get_consumption_weekly()
        renewable = await client.async_get_renewable_forecast()
        try:
            ecowatt = await client.async_get_ecowatt()
        except RteApiError as err:
            print(f"EcoWatt indisponible : {err}", file=sys.stderr)
            ecowatt = {}

    if dump_dir is not None:
        dump(client.raw_responses or {}, dump_dir)

    stock = stock_from_calendar(calendar, today + dt.timedelta(days=1))
    inputs = build_day_inputs(
        today,
        FORECAST_HORIZON_DAYS,
        merge_consumption(short_term, weekly),
        renewable,
        ecowatt=ecowatt,
        official=calendar,
    )
    forecasts = compute_forecast(inputs, stock)

    if as_json:
        print(
            json.dumps(
                [
                    {
                        "date": fc.day.isoformat(),
                        "color": fc.color.value,
                        "method": fc.method.value,
                        "confidence": fc.confidence,
                        "confidence_pct": fc.confidence_pct,
                        "confidence_summary": confidence_summary(fc),
                        "confidence_note": confidence_note(fc),
                        "peak_residual_mw": fc.peak_residual_mw,
                        "red_threshold_mw": fc.red_threshold_mw,
                        "net_consumption_mw": fc.net_consumption_mw,
                        "white_threshold_mw": fc.white_threshold_mw,
                    }
                    for fc in forecasts
                ],
                indent=2,
            )
        )
        return 0

    print(f"Aujourd'hui {today} — couleur officielle : {calendar.get(today, '—')}")
    print(f"Stock avant J+1 : rouge {stock.red}, blanc {stock.white}, bleu {stock.blue}")
    header = f"{'jour':<12}{'couleur':<8}{'méthode':<11}{'conf.':>6}"
    header += f"{'pointe CR':>11}{'seuil R':>9}{'CN':>9}{'seuil B':>9}"
    print(header)
    for fc in forecasts:
        conf = "—" if fc.confidence_pct is None else f"{fc.confidence_pct} %"
        est = " (ENR estimée)" if fc.renewable_estimated else ""
        print(
            f"{fc.day.isoformat():<12}{fc.color.value:<8}{fc.method.value:<11}{conf:>6}"
            f"{_fmt(fc.peak_residual_mw):>11}{_fmt(fc.red_threshold_mw):>9}"
            f"{_fmt(fc.net_consumption_mw):>9}{_fmt(fc.white_threshold_mw):>9}{est}"
        )
        print(f"{'':<12}↳ {confidence_summary(fc)}")
        print(f"{'':<14}{confidence_note(fc)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    parser.add_argument(
        "--dump", type=Path, metavar="DOSSIER", help="enregistre les réponses brutes de l'API"
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.json, args.dump)))
