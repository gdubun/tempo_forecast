# Tempo Forecast — intégration Home Assistant

> ⚠️ Le seuil rouge est une heuristique (tables RTE non publiées) : à calibrer, voir [docs/algo.md §9](docs/algo.md).

Prévision des couleurs **Tempo** (bleu / blanc / rouge) pour les jours J+1 à J+6,
selon les règles en vigueur depuis le 1er novembre 2026 :

- **rouge** : algorithme des jours PP (pointe de consommation résiduelle, tunnel mensuel, courbe guide, apurement, EcoWatt) ;
- **blanc** : algorithme historique RTE sur la consommation nette journalière ;
- **bleu** : le reste.

Les stocks restants sont calculés à partir du calendrier Tempo officiel RTE.

## Entités

| Entité | Description |
|---|---|
| Prévision J+1 … J+6 | `bleu` / `blanc` / `rouge`. Attributs : probabilités, confiance, méthode (`official`, `ecowatt`, `apurement`, `threshold`, `sunday`, `no_data`), fiabilité des données (`certain`, `high`, `medium`, `low`, `none`), `confidence_pct`, `confidence_summary`, `confidence_note`, pointe et seuils |
| Couleur du jour / de demain | Couleurs officielles RTE (demain : après publication) |
| Jours rouges / blancs / bleus restants, jours rouges tirés | Stocks de l'année Tempo |
| Confiance J+1 … J+6 | % de confiance dans la couleur prévue (qualité des données incluse). Attributs : `date`, `color`, `summary` (résumé court, ex. « Blanc très probable (76 %), rouge 24 % · données estimées »), `note` (explication détaillée en français) |
| Prochain jour rouge prévu | Date du premier rouge prévu dans l'horizon (inconnu si aucun). Attributs : `days_until`, `p_rouge`, `method`, `reliability`, `red_probabilities` (p_rouge de J+1 à J+6) |
| EcoWatt | Signal du jour `vert` / `orange` / `rouge` ; J+1 à J+3 en attributs. Dernière valeur conservée si l'API refuse l'appel (limite 1 / 15 min) |

## Installation

### HACS (dépôt personnalisé)
1. HACS → Intégrations → ⋮ → Dépôts personnalisés → URL de ce dépôt, catégorie *Integration*.
2. Installer **Tempo Forecast**, redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter → *Tempo Forecast*.

### Manuelle
Copier `custom_components/tempo_forecast` dans `<config>/custom_components/`.

Un compte sur [data.rte-france.com](https://data.rte-france.com) est nécessaire, avec une
application abonnée aux API *Consumption*, *Generation Forecast*, *Tempo Like Supply Contract*
et *EcoWatt*. Les seuils rouges se règlent dans les options de l'intégration.

## Structure

| Fichier | Rôle |
|---|---|
| `api.py` | Client async API RTE (OAuth2) et parsing |
| `calendar_rules.py` | Règles calendaires Tempo (Python pur) |
| `red_channel.py` / `white_channel.py` | Canaux rouge (PP) et blanc (Python pur) |
| `aggregation.py` | Séries horaires → entrées journalières, stocks (Python pur) |
| `forecast.py` | Simulation séquentielle J+1..J+6 (Python pur) |
| `diagnostics.py` | Diagnostics HA (identifiants masqués) |
| `coordinator.py` | Rafraîchissement périodique |
| `sensor.py` | Entités J+1 … J+6 |
| `config_flow.py` | Configuration UI |

Algorithme : voir [docs/algo.md](docs/algo.md).

## Développement

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
ruff check . && ruff format --check .
pytest

# Prévision hors HA (contrôle / calibration)
RTE_CLIENT_ID=... RTE_CLIENT_SECRET=... .venv/bin/python scripts/run_forecast.py

# Recalage des seuils rouges sur la saison écoulée (--save / --load pour rejouer hors ligne)
RTE_CLIENT_ID=... RTE_CLIENT_SECRET=... .venv/bin/python scripts/calibrate.py --save dumps/calib
```
