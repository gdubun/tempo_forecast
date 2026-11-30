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
RTE_TEMPO_CALENDAR_URL: Final = (
    f"{RTE_BASE_URL}/open_api/tempo_like_supply_contract/v1/tempo_like_calendars"
)
RTE_ECOWATT_URL: Final = f"{RTE_BASE_URL}/open_api/ecowatt/v5/signals"

# --- Algorithme blanc (seuil RTE 2026-2027, docs/algo.md §4) --------------
# Source : tableauseuils_tempoblanc_2627.xlsx (RTE). Coefficients saisonniers :
# à mettre à jour à chaque saison Tempo.
# Seuil_B(j) = A − B·j − C·Stock_BR, en MW de consommation nette.
WHITE_THRESHOLD_A_MW: Final = 92100.0
WHITE_THRESHOLD_B_MW_PER_DAY: Final = 225.0
WHITE_THRESHOLD_C_MW_PER_STOCK: Final = 375.0

# Journée tarifaire Tempo : 6h -> 6h (heure de Paris) pour la moyenne de CN.
TEMPO_DAY_START_HOUR: Final = 6
TIMEZONE: Final = "Europe/Paris"

# --- Algorithme rouge / PP (docs/algo.md §3) -------------------------------
# Tunnel mensuel cumulé en fin de mois : (min, courbe guide, max).
RED_TUNNEL: Final[dict[int, tuple[int, int, int]]] = {
    11: (0, 1, 3),
    12: (6, 6, 6),
    1: (13, 16, 19),
    2: (20, 21, 22),
    3: (22, 22, 22),
}

# Seuils heuristiques sur la pointe de conso résiduelle (MW), par mois.
# ⚠️ Non publiés par RTE. Recalés le 30/11/2026 (scripts/calibrate.py) sur novembre 2026 :
# 2 rouges seulement → À RECONFIRMER. Déc.-mars : profil initial (72/72/72/70/68 GW)
# remis à l'échelle de novembre.
DEFAULT_RED_BASE_THRESHOLD_MW: Final[dict[int, float]] = {
    11: 67400.0,
    12: 67400.0,
    1: 67400.0,
    2: 65500.0,
    3: 63700.0,
}
# Ressort de la courbe guide : seuil × (1 + λ1·écart + λ2·signe(écart)·écart²).
# ⚠️ Non publiés par RTE : valeurs de départ À CALIBRER.
DEFAULT_RED_LAMBDA1: Final = 0.01
DEFAULT_RED_LAMBDA2: Final = 0.002
# Marge multiplicative appliquée au seuil pour une décision à J-2 ou au-delà.
DEFAULT_RED_J2_MARGIN: Final = 0.002
# EcoWatt : niveau (1 vert, 2 orange, 3 rouge) à partir duquel un PP est imposé.
ECOWATT_RED_LEVEL: Final = 2

# --- Incertitude de prévision (écart-type relatif par horizon, en jours) ---
# J-2 ≈ 2,8 % (docs/algo.md §3.2) ; autres horizons extrapolés.
FORECAST_RELATIVE_SIGMA: Final[dict[int, float]] = {
    1: 0.020,
    2: 0.028,
    3: 0.035,
    4: 0.045,
    5: 0.055,
    6: 0.065,
}

# Incertitude supplémentaire (relative, ajoutée en quadrature) quand une donnée est dégradée.
# ⚠️ À CALIBRER.
SIGMA_RENEWABLE_ESTIMATED: Final = 0.03  # éolien/solaire extrapolés
SIGMA_WEEKLY_CONSUMPTION: Final = 0.02  # conso issue de la prévision hebdomadaire

# Options
CONF_RED_BASE_THRESHOLD: Final = "red_base_threshold_mw"
CONF_RED_LAMBDA1: Final = "red_lambda1"
CONF_RED_LAMBDA2: Final = "red_lambda2"
CONF_MAX_CONSECUTIVE_RED: Final = "max_consecutive_red"
