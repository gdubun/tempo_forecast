# Changelog

Toutes les évolutions notables de l'intégration sont consignées ici.

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet
respecte le [versionnage sémantique](https://semver.org/lang/fr/).

## [Non publié]

## [0.3.0] — 2026-11-30

### Ajouté

- `CHANGELOG.md`.

### Modifié

- Seuil blanc : application des coefficients RTE 2026-2027 (`tableauseuils_tempoblanc_2627.xlsx`).
  Le seuil s'exprime maintenant directement en MW : `92 100 − 225 × j − 375 × Stock_BR`.
  Il remplace la formule historique normalisée de 2014.
  Sur novembre 2026, la règle ne commet plus qu'1 erreur sur 23 jours, contre 3 auparavant.
- `docs/algo.md` : sections 1 à 8 mises à jour (seuil blanc, exclusion PP des 24 et 31 décembre confirmée par RTE), section 9 complétée (hypothèses et recalage).

### Supprimé

- Attributs `cn_norm` et `seuil_br` du capteur Prévision. C'étaient des grandeurs normalisées de l'ancienne formule.
  Utiliser `net_consumption_mw` et `white_threshold_mw`.

## [0.2.0] — 2026-11-30

Première version publiée.

### Ajouté

- **Prévision J+1 à J+6** des couleurs Tempo, selon les règles en vigueur depuis le 1er novembre 2026 :
  - rouge : heuristique des jours PP, avec pointe de consommation résiduelle, tunnel mensuel, courbe guide, apurement et forçage par EcoWatt ;
  - blanc : algorithme historique RTE sur la consommation nette ;
  - la simulation est séquentielle et consomme les stocks jour par jour.
- **Probabilités par couleur**. L'incertitude augmente avec l'échéance. Elle est élargie quand l'éolien et le solaire sont estimés, ou quand la consommation provient de la prévision hebdomadaire.
- **Confiance par jour** :
  - `confidence_pct` ;
  - une note détaillée en français (`confidence_note`) ;
  - un résumé court (`confidence_summary`) ;
  - six capteurs « Confiance J+1 … J+6 » en %.
- **Capteurs** :
  - couleurs officielles du jour et de demain ;
  - stocks rouge, blanc et bleu restants, et nombre de jours rouges tirés ;
  - prochain jour rouge prévu ;
  - signal EcoWatt, dont la dernière valeur est conservée si l'API limite les appels ;
  - fiabilité des données par échéance.
- **Client API RTE** (OAuth2) : consommation court terme, hebdomadaire et annuelle, prévisions de production, calendrier Tempo et EcoWatt.
- **Configuration depuis l'interface** : réauthentification, options pour les seuils rouges mensuels et λ1/λ2, et diagnostics où les identifiants sont masqués.
- **Scripts hors Home Assistant** :
  - `scripts/run_forecast.py` calcule la prévision ; `--dump` enregistre les réponses brutes de l'API ;
  - `scripts/calibrate.py` recale l'heuristique rouge et contrôle la règle blanche sur la saison écoulée.
- **Seuils rouges par défaut** issus d'un premier recalage sur novembre 2026. Ils restent indicatifs, car peu de jours rouges étaient disponibles.
- **README** : carte Lovelace d'exemple et logo et icône au format home-assistant/brands (`brand/`).
- **Documentation** de l'algorithme et des hypothèses d'implémentation dans `docs/algo.md`.

[Non publié]: https://github.com/gdubun/tempo_forecast/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/gdubun/tempo_forecast/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/gdubun/tempo_forecast/releases/tag/v0.2.0
