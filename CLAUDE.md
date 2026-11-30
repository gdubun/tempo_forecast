# ha-tempo

Intégration Home Assistant `tempo_forecast` : prévision des couleurs Tempo (RTE) J+1..J+6.

## Conventions
- `forecast.py` et `calendar_rules.py` : Python pur, **aucun import `homeassistant`** (testables seuls).
- `api.py` : seul module qui fait de l'I/O réseau (aiohttp, session fournie par HA).
- Couleurs : `calendar_rules.TempoColor` (`bleu`/`blanc`/`rouge`).
- Identifiants RTE : uniquement via la config entry (ou variables d'env pour le script legacy). Jamais en dur.
- `docs/legacy/` : référence de l'ancien algorithme, ne pas modifier ni importer ; exclu de ruff/pre-commit.
- Algorithme documenté dans `docs/algorithme.md` — le tenir à jour avec le code.

## Commandes
- Lint : `ruff check . && ruff format --check .`
- Tests : `pytest`
