# Tempo Forecast — intégration Home Assistant

> 🚧 En construction : structure du dépôt en place, algorithme non implémenté.

Prévision des couleurs **Tempo** (bleu / blanc / rouge) pour les jours J+1 à J+6,
calculée à partir des données publiques RTE (consommation prévue, production
renouvelable prévue) et des règles d'attribution Tempo.

## Installation

### HACS (dépôt personnalisé)
1. HACS → Intégrations → ⋮ → Dépôts personnalisés → URL de ce dépôt, catégorie *Integration*.
2. Installer **Tempo Forecast**, redémarrer Home Assistant.
3. Paramètres → Appareils et services → Ajouter → *Tempo Forecast*.

### Manuelle
Copier `custom_components/tempo_forecast` dans `<config>/custom_components/`.

Un compte sur [data.rte-france.com](https://data.rte-france.com) est nécessaire
(application abonnée aux API *Consumption* et *Generation Forecast*).

## Structure

| Fichier | Rôle |
|---|---|
| `api.py` | Client async API RTE (OAuth2) |
| `calendar_rules.py` | Règles calendaires Tempo (Python pur) |
| `forecast.py` | Algorithme de prévision (Python pur) |
| `coordinator.py` | Rafraîchissement périodique |
| `sensor.py` | Entités J+1 … J+6 |
| `config_flow.py` | Configuration UI |

Algorithme : voir [docs/algorithme.md](docs/algorithme.md).

## Développement

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
ruff check . && ruff format --check .
pytest
```
