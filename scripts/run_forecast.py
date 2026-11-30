#!/usr/bin/env python3
"""Calcule la prévision Tempo hors Home Assistant (contrôle et calibration).

Usage :
    RTE_CLIENT_ID=... RTE_CLIENT_SECRET=... .venv/bin/python scripts/run_forecast.py [--json]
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

from custom_components.tempo_forecast.aggregation import (
    build_day_inputs,
    merge_consumption,
    stock_from_calendar,
)
from custom_components.tempo_forecast.api import PARIS, RteApiError, RteClient
from custom_components.tempo_forecast.calendar_rules import tempo_year_start
from custom_components.tempo_forecast.const import FORECAST_HORIZON_DAYS
from custom_components.tempo_forecast.forecast import compute_forecast


def _fmt(value: float | None, digits: int = 0) -> str:
    return "—" if value is None else f"{value:,.{digits}f}".replace(",", " ")


async def main(as_json: bool) -> int:
    client_id = os.environ.get("RTE_CLIENT_ID")
    client_secret = os.environ.get("RTE_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("RTE_CLIENT_ID et RTE_CLIENT_SECRET sont requis.", file=sys.stderr)
        return 2

    today = dt.datetime.now(PARIS).date()
    async with aiohttp.ClientSession() as session:
        client = RteClient(session, client_id, client_secret)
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
        conf = "—" if fc.confidence is None else f"{fc.confidence:.0%}"
        est = " (ENR estimée)" if fc.renewable_estimated else ""
        print(
            f"{fc.day.isoformat():<12}{fc.color.value:<8}{fc.method.value:<11}{conf:>6}"
            f"{_fmt(fc.peak_residual_mw):>11}{_fmt(fc.red_threshold_mw):>9}"
            f"{_fmt(fc.net_consumption_mw):>9}{_fmt(fc.white_threshold_mw):>9}{est}"
        )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    sys.exit(asyncio.run(main(parser.parse_args().json)))
