# ha-tempo

Intégration Home Assistant `tempo_forecast` : prévision des couleurs Tempo (RTE) J+1..J+6.

## Conventions
- `calendar_rules.py`, `red_channel.py`, `white_channel.py`, `aggregation.py`, `forecast.py` : Python pur, **aucun import `homeassistant`**.
- `api.py` : seul module qui fait de l'I/O réseau (aiohttp, session fournie par HA).
- Couleurs : `calendar_rules.TempoColor` (`bleu`/`blanc`/`rouge`).
- Identifiants RTE : uniquement via la config entry (ou variables d'env pour le script legacy). Jamais en dur.
- `brand/` : logo et icône (PNG au format home-assistant/brands + sources SVG). HA ne lit pas de logo local : il faut une PR sur home-assistant/brands.
- `docs/legacy/` : référence de l'ancien algorithme, ne pas modifier ni importer ; exclu de ruff/pre-commit.
- Algorithme documenté dans `docs/algo.md` (§9 = implémentation et hypothèses) — le tenir à jour avec le code.
- Constantes non publiées par RTE (seuils rouges, λ, σ) : dans `const.py`, marquées « À CALIBRER ».
- Coefficients du seuil blanc (A, B, C) : publiés par RTE **chaque saison**, dans `const.py` ; à mettre à jour avec `docs/algo.md` §4.

## Commandes
- Lint : `ruff check . && ruff format --check .`
- Tests : `.venv/bin/pytest`
- Prévision réelle hors HA : `RTE_CLIENT_ID=… RTE_CLIENT_SECRET=… .venv/bin/python scripts/run_forecast.py`
