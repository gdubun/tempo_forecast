"""Constantes de l'intégration Tempo Forecast."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "tempo_forecast"

# Clés de configuration (config entry)
CONF_CLIENT_ID: Final = "client_id"
CONF_CLIENT_SECRET: Final = "client_secret"

# Quotas annuels Tempo (année Tempo du 1er septembre au 31 août)
RED_DAYS_PER_YEAR: Final = 22
WHITE_DAYS_PER_YEAR: Final = 43
BLUE_DAYS_PER_YEAR: Final = 300

# Horizon de prévision (J+1 .. J+N)
FORECAST_HORIZON_DAYS: Final = 6

# API RTE (data.rte-france.com)
RTE_BASE_URL: Final = "https://digital.iservices.rte-france.com"
RTE_TOKEN_URL: Final = f"{RTE_BASE_URL}/token/oauth/"
RTE_CONSUMPTION_SHORT_TERM_URL: Final = f"{RTE_BASE_URL}/open_api/consumption/v1/short_term"
RTE_CONSUMPTION_WEEKLY_URL: Final = f"{RTE_BASE_URL}/open_api/consumption/v1/weekly_forecasts"
RTE_CONSUMPTION_ANNUAL_URL: Final = f"{RTE_BASE_URL}/open_api/consumption/v1/annual_forecasts"
RTE_GENERATION_FORECAST_URL: Final = f"{RTE_BASE_URL}/open_api/generation_forecast/v3/forecasts"
