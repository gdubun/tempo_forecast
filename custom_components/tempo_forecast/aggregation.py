"""Passage des séries horaires RTE aux entrées journalières de la prévision. Python pur."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator, Mapping, Set

from .api import PARIS, Series
from .calendar_rules import (
    TempoColor,
    blue_days_in_tempo_year,
    tempo_year_start,
)
from .const import RED_DAYS_PER_YEAR, TEMPO_DAY_START_HOUR, WHITE_DAYS_PER_YEAR
from .forecast import DayInputs, TempoStock

# Nombre minimal d'heures couvertes pour qu'une fenêtre de 24 h soit exploitable.
MIN_HOURS = 20
# Profil ENR de secours : construit sur le dernier jour publié s'il couvre assez d'heures.


def _hours(start: dt.datetime, end: dt.datetime) -> Iterator[dt.datetime]:
    """Heures pleines de ``start`` (inclus) à ``end`` (exclu), robuste aux changements d'heure."""
    current = start.astimezone(dt.UTC)
    stop = end.astimezone(dt.UTC)
    while current < stop:
        yield current.astimezone(PARIS)
        current += dt.timedelta(hours=1)


def _local(day: dt.date, hour: int = 0) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(hour), PARIS)


def renewable_fallback(renewable: Mapping[dt.datetime, float]) -> dict[int, float] | None:
    """Profil horaire (heure locale → MW) du dernier jour de prévision ENR disponible.

    RTE ne publie l'éolien et le solaire que pour J (le matin) ou J+1 (après ~16h) :
    au-delà, on reprend ce profil, ce qui conserve la forme du solaire (nul à la pointe
    du soir) au lieu d'une moyenne constante.
    """
    by_day: dict[dt.date, dict[int, list[float]]] = {}
    for ts, value in renewable.items():
        by_day.setdefault(ts.date(), {}).setdefault(ts.hour, []).append(value)
    for day in sorted(by_day, reverse=True):
        hours = by_day[day]
        if len(hours) >= MIN_HOURS:
            return {h: sum(v) / len(v) for h, v in hours.items()}
    return None


def _fallback_value(profile: Mapping[int, float], ts: dt.datetime) -> float:
    value = profile.get(ts.hour)
    return value if value is not None else sum(profile.values()) / len(profile)


def _residual(
    start: dt.datetime,
    end: dt.datetime,
    consumption: Mapping[dt.datetime, float],
    renewable: Mapping[dt.datetime, float],
    fallback: Mapping[int, float] | None,
) -> tuple[list[float], bool] | None:
    """Conso résiduelle horaire sur la fenêtre, et si l'ENR a été extrapolée."""
    values: list[float] = []
    estimated = False
    for ts in _hours(start, end):
        cons = consumption.get(ts)
        if cons is None:
            continue
        ren = renewable.get(ts)
        if ren is None:
            if fallback is None:
                continue
            ren, estimated = _fallback_value(fallback, ts), True
        values.append(cons - ren)
    if len(values) < MIN_HOURS:
        return None
    return values, estimated


def build_day_inputs(
    today: dt.date,
    horizon_days: int,
    consumption: Mapping[dt.datetime, float],
    renewable: Mapping[dt.datetime, float],
    ecowatt: Mapping[dt.date, int] | None = None,
    official: Mapping[dt.date, TempoColor] | None = None,
    short_term_hours: Set[dt.datetime] | None = None,
) -> list[DayInputs]:
    """Construit les entrées J+1..J+horizon.

    - pointe de conso résiduelle : max horaire sur le jour civil (0h→24h) ;
    - conso nette : moyenne horaire sur la journée tarifaire (6h→6h le lendemain).

    ``short_term_hours`` : heures couvertes par la prévision court terme ; les autres
    viennent de l'hebdomadaire (moins précise) et sont signalées.
    """
    ecowatt = ecowatt or {}
    official = official or {}
    fallback = renewable_fallback(renewable)
    inputs: list[DayInputs] = []
    for offset in range(1, horizon_days + 1):
        day = today + dt.timedelta(days=offset)
        next_day = day + dt.timedelta(days=1)
        peak = _residual(_local(day), _local(next_day), consumption, renewable, fallback)
        net = _residual(
            _local(day, TEMPO_DAY_START_HOUR),
            _local(next_day, TEMPO_DAY_START_HOUR),
            consumption,
            renewable,
            fallback,
        )
        from_weekly = short_term_hours is not None and any(
            ts in consumption and ts not in short_term_hours
            for ts in _hours(_local(day), _local(next_day, TEMPO_DAY_START_HOUR))
        )
        inputs.append(
            DayInputs(
                day=day,
                horizon=offset,
                peak_residual_mw=max(peak[0]) if peak else None,
                net_consumption_mw=sum(net[0]) / len(net[0]) if net else None,
                ecowatt_level=ecowatt.get(day),
                official_color=official.get(day),
                renewable_estimated=bool((peak and peak[1]) or (net and net[1])),
                consumption_from_weekly=from_weekly,
            )
        )
    return inputs


def merge_consumption(short_term: Series, weekly: Series) -> Series:
    """Court terme prioritaire sur l'hebdomadaire."""
    return {**weekly, **short_term}


def stock_from_calendar(calendar: Mapping[dt.date, TempoColor], first_day: dt.date) -> TempoStock:
    """Stock restant avant ``first_day``, d'après les couleurs officielles de l'année Tempo."""
    start = tempo_year_start(first_day)
    counts = dict.fromkeys(TempoColor, 0)
    for day, color in calendar.items():
        if start <= day < first_day:
            counts[color] += 1
    consecutive = 0
    day = first_day - dt.timedelta(days=1)
    while calendar.get(day) is TempoColor.RED:
        consecutive += 1
        day -= dt.timedelta(days=1)
    return TempoStock(
        red=max(RED_DAYS_PER_YEAR - counts[TempoColor.RED], 0),
        white=max(WHITE_DAYS_PER_YEAR - counts[TempoColor.WHITE], 0),
        blue=max(blue_days_in_tempo_year(first_day) - counts[TempoColor.BLUE], 0),
        consecutive_reds=consecutive,
    )
