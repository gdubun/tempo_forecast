"""Client asynchrone pour l'API RTE (OAuth2 client_credentials).

Aucune dépendance Home Assistant : reçoit une ``aiohttp.ClientSession``.
"""

from __future__ import annotations

import datetime as dt

import aiohttp


class RteApiError(Exception):
    """Erreur générique de l'API RTE."""


class RteAuthError(RteApiError):
    """Identifiants RTE invalides."""


class RteClient:
    """Accès aux endpoints RTE utilisés par la prévision."""

    def __init__(self, session: aiohttp.ClientSession, client_id: str, client_secret: str) -> None:
        self._session = session
        self._client_id = client_id
        self._client_secret = client_secret

    async def async_get_token(self) -> str:
        """Obtient (ou réutilise) un jeton d'accès."""
        raise NotImplementedError

    async def async_get_consumption_short_term(self) -> dict[dt.date, float]:
        """Consommation prévue court terme, moyenne journalière (MW)."""
        raise NotImplementedError

    async def async_get_consumption_weekly(self) -> dict[dt.date, float]:
        """Consommation prévue hebdomadaire, moyenne journalière (MW)."""
        raise NotImplementedError

    async def async_get_consumption_annual(self) -> dict[dt.date, float]:
        """Prévisions annuelles de consommation (MW)."""
        raise NotImplementedError

    async def async_get_generation_forecast(self) -> dict[dt.date, float]:
        """Production renouvelable prévue (éolien + solaire), moyenne journalière (MW)."""
        raise NotImplementedError
