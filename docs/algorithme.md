# Algorithme de prévision Tempo

## Règles Tempo (contraintes dures)
- Année Tempo : 1er septembre → 31 août.
- Quotas : 22 rouges, 43 blancs, 300 bleus (365 jours).
- Rouge : uniquement du 1er novembre au 31 mars, hors samedi, dimanche et jours fériés.
- Blanc : jamais le dimanche.
- TODO : vérifier les règles en vigueur (source RTE à citer ici).

## Ancien algorithme (`docs/legacy/tempo_prevision_simple.py`)
- Conso nette = consommation prévue − production renouvelable prévue (MW, moyenne journalière).
- Normalisation : `Z = (C_net − C_MEAN) / C_STD` (puis variante « façon RTE » via quantiles sur prévisions annuelles).
- Seuils dépendant du jour de l'année Tempo `j` et des stocks restants :
  - `S_BR = 4.00 − 0.015·j − 0.026·(rouges + blancs restants)`
  - `S_R  = 3.15 − 0.010·j − 0.031·rouges restants`
- Probabilités par couleur, ajustements empiriques (zone médiane, densité de rouges), score de confiance.
- Entrées manuelles : rouges / blancs restants, couleur réelle de J+1.

## Nouvel algorithme RTE
TODO : décrire les changements (formules, seuils, paramètres, source officielle).

## Écarts à traiter
TODO : tableau ancien vs nouveau, impacts sur `forecast.py`.

## Validation
TODO : jeux de données historiques (couleurs réelles + conso) dans `tests/fixtures/`.
