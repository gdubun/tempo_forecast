"""Client asynchrone pour l'API RTE (data.rte-france.com, OAuth2 client_credentials).

Aucune dépendance Home Assistant : reçoit une ``aiohttp.ClientSession``.
Les fonctions ``parse_*`` sont pures et testées sur des fixtures JSON.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import time
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from .calendar_rules import TempoColor
from .const import (
    RTE_CONSUMPTION_SHORT_TERM_URL,
    RTE_CONSUMPTION_WEEKLY_URL,
    RTE_ECOWATT_URL,
    RTE_GENERATION_FORECAST_URL,
    RTE_TEMPO_CALENDAR_URL,
    RTE_TOKEN_URL,
    TIMEZONE,
)

_LOGGER = logging.getLogger(__name__)

PARIS = ZoneInfo(TIMEZONE)
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
ECOWATT_MIN_INTERVAL_S = 15 * 60  # limite RTE : 1 appel / 15 min
RENEWABLE_TYPES = ("WIND_ONSHORE", "WIND_OFFSHORE", "SOLAR")
# Priorité des prévisions de production : la plus récente d'abord.
GENERATION_TYPE_PRIORITY = ("CURRENT", "ID", "D-1", "D-2", "D-3")
SHORT_TERM_TYPE_PRIORITY = ("ID", "D-1", "D-2")
HISTORY_CHUNK = dt.timedelta(days=7)
TEMPO_COLORS = {"BLUE": TempoColor.BLUE, "WHITE": TempoColor.WHITE, "RED": TempoColor.RED}

Series = dict[dt.datetime, float]


class RteApiError(Exception):
    """Erreur générique de l'API RTE."""


class RteAuthError(RteApiError):
    """Identifiants RTE invalides ou application non abonnée."""


# --- Parsing (pur) ----------------------------------------------------------


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _parse_ts(raw: Any) -> dt.datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        ts = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=PARIS)
    return ts.astimezone(PARIS)


def _parse_values(values: Iterable[Any]) -> Series:
    series: Series = {}
    for item in values:
        if not isinstance(item, dict):
            continue
        ts = _parse_ts(item.get("start_date"))
        value = item.get("value")
        if ts is None or not isinstance(value, int | float):
            continue
        series[ts] = float(value)
    return series


def to_hourly(series: Mapping[dt.datetime, float]) -> Series:
    """Moyenne par heure pleine (les pas RTE sont de 15, 30 ou 60 min)."""
    buckets: dict[dt.datetime, list[float]] = defaultdict(list)
    for ts, value in series.items():
        buckets[ts.replace(minute=0, second=0, microsecond=0)].append(value)
    return {ts: sum(vals) / len(vals) for ts, vals in sorted(buckets.items())}


def _merge_by_priority(by_type: Mapping[str, Series], priority: Iterable[str]) -> Series:
    """Fusionne des séries : pour chaque instant, la source la plus prioritaire gagne."""
    merged: Series = {}
    for kind in reversed(tuple(priority)):
        merged.update(by_type.get(kind, {}))
    return merged


def parse_short_term(
    data: Mapping[str, Any], priority: Iterable[str] = SHORT_TERM_TYPE_PRIORITY
) -> Series:
    """Consommation court terme → série horaire (MW), prévision la plus récente."""
    by_type: dict[str, Series] = defaultdict(dict)
    for block in _as_list(data.get("short_term")):
        if isinstance(block, dict):
            by_type[str(block.get("type"))].update(_parse_values(_as_list(block.get("values"))))
    return to_hourly(_merge_by_priority(by_type, priority))


def parse_weekly(data: Mapping[str, Any]) -> Series:
    """Prévisions hebdomadaires → série horaire (MW), bloc le plus récent gagnant."""
    blocks = [b for b in _as_list(data.get("weekly_forecasts")) if isinstance(b, dict)]
    blocks.sort(key=lambda b: str(b.get("updated_date", "")))
    merged: Series = {}
    for block in blocks:
        merged.update(_parse_values(_as_list(block.get("values"))))
    return to_hourly(merged)


def parse_generation(data: Mapping[str, Any]) -> Series:
    """Production éolienne + solaire prévue → série horaire (MW).

    Pour chaque filière, la prévision la plus récente est retenue à chaque heure,
    puis les filières sont additionnées (uniquement aux heures où toutes sont présentes).
    """
    per_prod: dict[str, dict[str, Series]] = defaultdict(lambda: defaultdict(dict))
    for block in _as_list(data.get("forecasts")):
        if not isinstance(block, dict):
            continue
        prod = block.get("production_type")
        if prod not in RENEWABLE_TYPES:
            continue
        per_prod[prod][str(block.get("type"))].update(_parse_values(_as_list(block.get("values"))))
    hourly = {
        prod: to_hourly(_merge_by_priority(by_type, GENERATION_TYPE_PRIORITY))
        for prod, by_type in per_prod.items()
    }
    if not hourly:
        return {}
    common = set.intersection(*(set(s) for s in hourly.values()))
    return {ts: sum(s[ts] for s in hourly.values()) for ts in sorted(common)}


def parse_tempo_calendar(data: Mapping[str, Any]) -> dict[dt.date, TempoColor]:
    """Calendrier Tempo officiel → {jour: couleur}."""
    calendar: dict[dt.date, TempoColor] = {}
    for block in _as_list(data.get("tempo_like_calendars")):
        if not isinstance(block, dict):
            continue
        for item in _as_list(block.get("values")):
            if not isinstance(item, dict):
                continue
            ts = _parse_ts(item.get("start_date"))
            color = TEMPO_COLORS.get(str(item.get("value")))
            if ts is not None and color is not None:
                calendar[ts.date()] = color
    return calendar


def parse_ecowatt(data: Mapping[str, Any]) -> dict[dt.date, int]:
    """Signaux EcoWatt → {jour: niveau} (1 vert, 2 orange, 3 rouge)."""
    levels: dict[dt.date, int] = {}
    for item in _as_list(data.get("signals")):
        if not isinstance(item, dict):
            continue
        ts = _parse_ts(item.get("jour"))
        level = item.get("dvalue")
        if ts is not None and isinstance(level, int):
            levels[ts.date()] = level
    return levels


def _rte_date(day: dt.date) -> str:
    """Format de date attendu par RTE : 2026-12-01T00:00:00+01:00."""
    return dt.datetime.combine(day, dt.time(), PARIS).isoformat()


# --- Client -----------------------------------------------------------------


class RteClient:
    """Accès aux endpoints RTE utilisés par la prévision."""

    def __init__(self, session: aiohttp.ClientSession, client_id: str, client_secret: str) -> None:
        self._session = session
        self._auth = aiohttp.BasicAuth(client_id, client_secret)
        self._token: str | None = None
        self._token_expiry = 0.0
        self._token_lock = asyncio.Lock()
        self._ecowatt_cache: tuple[float, dict[dt.date, int]] | None = None
        # Réponses brutes par URL, renseignées seulement si activé (diagnostic / fixtures).
        self.raw_responses: dict[str, Any] | None = None

    async def async_get_token(self, force: bool = False) -> str:
        """Obtient un jeton d'accès, réutilisé jusqu'à son expiration."""
        async with self._token_lock:
            if not force and self._token and time.monotonic() < self._token_expiry:
                return self._token
            try:
                async with self._session.post(
                    RTE_TOKEN_URL,
                    auth=self._auth,
                    data={"grant_type": "client_credentials"},
                    timeout=REQUEST_TIMEOUT,
                ) as resp:
                    if resp.status in (400, 401, 403):
                        raise RteAuthError(f"Authentification RTE refusée ({resp.status})")
                    resp.raise_for_status()
                    payload = await resp.json()
            except (aiohttp.ClientError, TimeoutError) as err:
                raise RteApiError(f"Jeton RTE indisponible : {err}") from err
            token = payload.get("access_token")
            if not token:
                raise RteAuthError("Réponse de jeton RTE sans access_token")
            expires_in = float(payload.get("expires_in", 3600))
            self._token = token
            self._token_expiry = time.monotonic() + max(expires_in - 60, 0)
            return token

    async def _get(self, url: str, params: Mapping[str, str] | None = None) -> dict[str, Any]:
        for attempt in (1, 2):
            token = await self.async_get_token(force=attempt == 2)
            try:
                async with self._session.get(
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                    timeout=REQUEST_TIMEOUT,
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        continue
                    if resp.status in (401, 403):
                        raise RteAuthError(f"Accès refusé à {url} ({resp.status})")
                    if resp.status >= 400:
                        body = await resp.text()
                        raise RteApiError(f"{url} → HTTP {resp.status} : {body[:200]}")
                    data = await resp.json()
                    if self.raw_responses is not None:
                        self.raw_responses[url] = data
                    return data
            except (aiohttp.ClientError, TimeoutError) as err:
                raise RteApiError(f"Erreur réseau sur {url} : {err}") from err
        raise RteAuthError(f"Accès refusé à {url}")

    async def async_get_consumption_short_term(self) -> Series:
        """Consommation prévue court terme (J, J+1, J+2), horaire, MW."""
        return parse_short_term(await self._get(RTE_CONSUMPTION_SHORT_TERM_URL))

    async def async_get_consumption_weekly(self) -> Series:
        """Consommation prévue hebdomadaire, horaire, MW."""
        return parse_weekly(await self._get(RTE_CONSUMPTION_WEEKLY_URL))

    async def async_get_renewable_forecast(self) -> Series:
        """Production éolienne + solaire prévue, horaire, MW."""
        # Filtrage des filières côté client (paramètres éprouvés par le script legacy).
        data = await self._get(RTE_GENERATION_FORECAST_URL, {"type": "D-1,D-2,D-3"})
        return parse_generation(data)

    async def _history(self, start: dt.date, end: dt.date, fetch) -> Series:
        """Concatène des requêtes par tranches de 7 jours (limites de période RTE)."""
        series: Series = {}
        chunk_start = start
        while chunk_start < end:
            chunk_end = min(chunk_start + HISTORY_CHUNK, end)
            series.update(await fetch(chunk_start, chunk_end))
            chunk_start = chunk_end
        return series

    async def async_get_consumption_history(
        self, start: dt.date, end: dt.date, kind: str = "D-1"
    ) -> Series:
        """Consommation passée (prévision ``kind`` ou ``REALISED``), horaire, MW."""

        async def fetch(a: dt.date, b: dt.date) -> Series:
            data = await self._get(
                RTE_CONSUMPTION_SHORT_TERM_URL,
                {"type": kind, "start_date": _rte_date(a), "end_date": _rte_date(b)},
            )
            return parse_short_term(data, (kind,))

        return await self._history(start, end, fetch)

    async def async_get_renewable_history(self, start: dt.date, end: dt.date) -> Series:
        """Prévisions D-1 passées d'éolien + solaire, horaire, MW."""

        async def fetch(a: dt.date, b: dt.date) -> Series:
            data = await self._get(
                RTE_GENERATION_FORECAST_URL,
                {"type": "D-1", "start_date": _rte_date(a), "end_date": _rte_date(b)},
            )
            return parse_generation(data)

        return await self._history(start, end, fetch)

    async def async_get_tempo_calendar(
        self, start: dt.date, end: dt.date
    ) -> dict[dt.date, TempoColor]:
        """Couleurs Tempo officielles de ``start`` (inclus) à ``end`` (exclu)."""
        data = await self._get(
            RTE_TEMPO_CALENDAR_URL,
            {"start_date": _rte_date(start), "end_date": _rte_date(end)},
        )
        return parse_tempo_calendar(data)

    async def async_get_ecowatt(self) -> dict[dt.date, int]:
        """Niveaux EcoWatt J..J+3 (mis en cache 15 min, limite RTE)."""
        now = time.monotonic()
        if self._ecowatt_cache and now - self._ecowatt_cache[0] < ECOWATT_MIN_INTERVAL_S:
            return self._ecowatt_cache[1]
        levels = parse_ecowatt(await self._get(RTE_ECOWATT_URL))
        self._ecowatt_cache = (now, levels)
        return levels
