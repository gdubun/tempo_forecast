"""DataUpdateCoordinator : récupère les données RTE et calcule la prévision.

TODO: TempoForecastCoordinator(DataUpdateCoordinator[list[DayForecast]])
  - _async_update_data : appels api.RteClient puis forecast.compute_forecast
  - intervalle de mise à jour à définir (données RTE rafraîchies quelques fois par jour)
"""

from __future__ import annotations
