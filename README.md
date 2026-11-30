<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/dark_logo@2x.png">
    <img src="brand/logo@2x.png" alt="Tempo Forecast" width="480">
  </picture>
</p>

# Tempo Forecast — intégration Home Assistant

> ⚠️ Le seuil rouge est une heuristique (tables RTE non publiées) : à calibrer, voir [docs/algo.md §9](docs/algo.md).

Prévision des couleurs **Tempo** (bleu / blanc / rouge) pour les jours J+1 à J+6,
selon les règles en vigueur depuis le 1er novembre 2026 :

- **rouge** : algorithme des jours PP (pointe de consommation résiduelle, tunnel mensuel, courbe guide, apurement, EcoWatt) ;
- **blanc** : seuil RTE 2026-2027 sur la consommation nette journalière (92 100 − 225 × j − 375 × stock blanc+rouge, en MW) ;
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

## Carte Lovelace d'exemple

Carte composée uniquement de cartes natives (aucune carte custom à installer). Les
identifiants d'entités sont ceux d'une instance **en français** ; adaptez-les si votre
instance est dans une autre langue (ex. `sensor.tempo_forecast_forecast_d_1` en anglais).

```yaml
type: vertical-stack
cards:
  # Aujourd'hui / demain (couleurs officielles) et EcoWatt
  - type: glance
    title: Tempo
    columns: 3
    entities:
      - entity: sensor.tempo_forecast_couleur_du_jour
        name: Aujourd'hui
      - entity: sensor.tempo_forecast_couleur_de_demain
        name: Demain
      - entity: sensor.tempo_forecast_ecowatt
        name: EcoWatt

  # Prévision J+1 → J+6 avec le résumé de confiance
  - type: markdown
    title: Prévision
    content: |
      {% set pastille = {'bleu': '🔵', 'blanc': '⚪', 'rouge': '🔴'} %}
      {% set jours = ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'] %}
      | Jour | | Prévision |
      |:--|:-:|:--|
      {% for i in range(1, 7) -%}
      {%- set e = 'sensor.tempo_forecast_prevision_j_' ~ i -%}
      {%- set d = state_attr(e, 'date') | as_datetime if state_attr(e, 'date') else none -%}
      | {{ jours[d.weekday()] ~ ' ' ~ d.strftime('%d/%m') if d else 'J+' ~ i }} | {{ pastille.get(states(e), '❔') }} | {{ state_attr(e, 'confidence_summary') or '—' }} |
      {% endfor %}
      {%- set r = 'sensor.tempo_forecast_prochain_jour_rouge_prevu' %}
      {% if states(r) not in ['unknown', 'unavailable'] %}
      🔴 **Prochain rouge prévu : {{ (states(r) | as_datetime).strftime('%d/%m') }}**
      (dans {{ state_attr(r, 'days_until') }} j, {{ (state_attr(r, 'p_rouge') * 100) | round }} %)
      {% else %}
      Aucun jour rouge prévu sur 6 jours.
      {% endif %}

  # Note détaillée de demain (dépliable via l'entité)
  - type: entities
    entities:
      - entity: sensor.tempo_forecast_confiance_j_1
        name: Confiance demain
        secondary_info: last-updated
      - type: attribute
        entity: sensor.tempo_forecast_confiance_j_1
        attribute: note
        name: Pourquoi ?

  # Stocks restants de l'année Tempo
  - type: glance
    title: Jours restants
    columns: 3
    entities:
      - entity: sensor.tempo_forecast_jours_rouges_restants
        name: Rouges
      - entity: sensor.tempo_forecast_jours_blancs_restants
        name: Blancs
      - entity: sensor.tempo_forecast_jours_bleus_restants
        name: Bleus

  # Évolution de la confiance
  - type: history-graph
    title: Confiance J+1 / J+2 / J+3
    hours_to_show: 72
    entities:
      - sensor.tempo_forecast_confiance_j_1
      - sensor.tempo_forecast_confiance_j_2
      - sensor.tempo_forecast_confiance_j_3
```

Rendu du bloc « Prévision » :

| Jour | | Prévision |
|:--|:-:|:--|
| mar. 01/12 | ⚪ | Officiel RTE |
| mer. 02/12 | ⚪ | Blanc très probable (76 %), rouge 24 % · données estimées |
| jeu. 03/12 | ⚪ | Blanc très probable (86 %) · données estimées |
| … | | |
| dim. 06/12 | 🔵 | Dimanche, toujours bleu |

## Logo dans Home Assistant

Home Assistant et HACS n'affichent pas de logo stocké dans l'intégration : ils le
téléchargent depuis `brands.home-assistant.io`, alimenté par le dépôt
[home-assistant/brands](https://github.com/home-assistant/brands). Le dossier
[`brand/`](brand/) contient les fichiers au format attendu (`icon.png` 256×256,
`icon@2x.png` 512×512, `logo.png` / `dark_logo.png` hauteur 160, variantes `@2x`) ; il
suffit de copier les PNG dans `custom_integrations/tempo_forecast/` d'un fork de ce dépôt
et d'ouvrir une pull request. Les SVG sont les sources (non acceptées par le dépôt brands).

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
