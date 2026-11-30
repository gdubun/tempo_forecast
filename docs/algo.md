# Algorithme de sélection des couleurs Tempo — saison 2026-2027

## Sources

| Réf. | Document | Statut |
|---|---|---|
| [CRE-2026] | Délibération CRE n°2026-189 du 21 octobre 2026 (tirage des jours Tempo) | Lu intégralement |
| [RTE-PP] | Note RTE « Méthode de sélection des jours PP », 16 septembre 2026 | Lue intégralement |
| [CRE-2014] | Délibération CRE du 30 octobre 2014 (contraintes historiques) | Connue via [CRE-2026] |
| [RTE-Tempo] | Fiche RTE « Méthode de choix des jours Tempo » (algorithme historique) | **Non consultée** — formule historique conservée pour mémoire (§4.4) |
| [RTE-Blanc-2627] | `tableauseuils_tempoblanc_2627.xlsx` (RTE) — coefficients A, B, C du seuil blanc 2026-2027 | Coefficients relevés ; définitions de `j` et `Stock` non vérifiées dans le fichier |

Les éléments marqués ⚠️ sont des hypothèses ou des valeurs à confirmer.

---

## 1. Cadre général

L'année Tempo court du **1er septembre au 31 août**. Elle compte un stock fixe de jours.

| Couleur | Nombre | Période possible | Jours interdits |
|---|---|---|---|
| Rouge | 22 | 1er novembre → 31 mars | Samedi, dimanche, jours fériés nationaux, **24 et 31 décembre** (depuis le 01/11/2026) |
| Blanc | 43 | Toute l'année | Dimanche |
| Bleu | 300 (⚠️ 301 les années comportant un 29 février) | Toute l'année | — |

Le dimanche est toujours bleu.

Depuis le 1er novembre 2026, deux algorithmes coexistent :

- **Rouge** : algorithme des jours PP (période de pointe) du mécanisme de capacité. Un jour PP vaut un jour rouge Tempo.
- **Blanc** : algorithme RTE de 2014 dans sa forme, avec un seuil en MW recalibré pour 2026-2027 sur les données prospectives les plus récentes (§4).
- **Bleu** : tout jour ni rouge ni blanc.

---

## 2. Grandeurs d'entrée

| Grandeur | Utilisée pour | Définition |
|---|---|---|
| **Pointe de consommation résiduelle prévisionnelle** | Rouge (PP) | Maximum horaire de la prévision de consommation France hors effacement, moins la prévision de production éolienne et photovoltaïque. |
| **Consommation nette** (CN) | Blanc | Consommation France moins la production éolienne et solaire, moyenne journalière prévisionnelle. ⚠️ Fenêtre 6h→6h et éventuelle correction de température à confirmer. |
| **Stock_R** | Rouge | Nombre de jours rouges restant à tirer. |
| **Stock_BR** | Blanc | Nombre de jours blancs + rouges restant à tirer. |
| **j** | Blanc | Numéro du jour dans l'année Tempo (1 = 1er septembre). |
| **S(j)** | Rouge | Nombre cumulé de jours PP déjà tirés au jour j. |

Point d'attention : le rouge utilise une **pointe horaire**, le blanc une **moyenne journalière**. Les deux grandeurs ne sont pas directement comparables.

---

## 3. Jours rouges — algorithme PP (depuis le 01/11/2026)

### 3.1 Éligibilité

Un jour J est éligible au rouge si toutes les conditions suivantes sont réunies :

1. J est compris entre le 1er novembre et le 31 mars.
2. J est un jour ouvré (lundi au vendredi, vacances scolaires incluses).
3. J n'est pas un jour férié national.
4. J n'est ni le 24 ni le 31 décembre.
5. Stock_R > 0.
6. Le plafond du tunnel mensuel n'est pas déjà atteint (§3.3).

### 3.2 Seuils de décision (calibration annuelle, avant la saison)

RTE calcule les seuils une fois par an, avant le 1er novembre, en trois étapes.

**Étape 1 — Seuils J-1 bruts.** RTE optimise par **programmation dynamique** (équation de Bellman) sur 200 scénarios climatiques. L'objectif est de maximiser la somme des pointes de consommation résiduelle des jours tirés. Le seuil `seuil(j, s)` représente le gain espéré à attendre plutôt qu'à tirer aujourd'hui, pour un jour j et un stock déjà consommé s. Le tunnel mensuel min/max est intégré comme contrainte.

**Étape 2 — Ajustement par la courbe guide.** Un mécanisme de rappel, de type ressort, corrige le seuil selon l'écart entre le cumul réel et la cible de la courbe guide :

```
écart = S(j) − S_guide(j)

seuil_ajusté(j, s) = seuil(j, s) × (1 + λ1 × écart + λ2 × signe(écart) × écart²)
```

- Si l'écart est négatif (retard sur la courbe guide), le seuil baisse et le tirage est favorisé.
- Si l'écart est positif (avance sur la courbe guide), le seuil monte et le tirage est freiné.
- λ1 règle l'effet linéaire, λ2 l'effet quadratique. ⚠️ Leurs valeurs ne sont pas publiées dans la note.

**Étape 3 — Seuils J-2.** On applique aux seuils J-1 ajustés une **marge multiplicative**, car la prévision à J-2 est moins fiable. Statistiquement, l'écart J-2/J-1 vaut environ +0,2 % en moyenne, avec un écart-type d'environ 2,8 %. ⚠️ La valeur de la marge n'est pas publiée.

**Publication.** RTE publie pour chaque saison deux tableaux de seuils en MW, l'un pour J-1 et l'autre pour J-2. En ligne figure le jour, en colonne le nombre de jours PP restant à tirer.

### 3.3 Tunnel mensuel et courbe guide

Valeurs cumulées en fin de mois :

| Fin de mois | Min | Courbe guide | Max | Cible du mois |
|---|---|---|---|---|
| Novembre | 0 | 1 | 3 | 1 |
| Décembre | **6** | **6** | **6** | 5 |
| Janvier | 13 | 16 | 19 | 10 |
| Février | 20 | 21 | 22 | 5 |
| Mars | 22 | 22 | 22 | 1 |

Le 31 décembre, le cumul doit valoir **exactement 6**. Si le cumul approche du minimum en fin de mois, RTE tire des jours dits **d'apurement**, quelle que soit la consommation.

### 3.4 Décision quotidienne

| Canal | Critère | Fenêtre de décision |
|---|---|---|
| Normal | Pointe de consommation résiduelle prévue > seuil de la table | J-2 avant 12h (table J-2), sinon J-1 au plus tard à 9h30 (table J-1) |
| Exceptionnel | EcoWatt orange ou rouge | De J-3 à J-1 19h |
| Aucun tirage | — | « Non PP » publié en J-1 à 19h |

Un jour PP publié n'est **jamais révisé**.

**Exception** : si un EcoWatt orange ou rouge survient après 10h30 en J-1 alors qu'un vert était prévu, un jour PP est imposé **sans** jour rouge Tempo.

### 3.5 Plages horaires

Côté mécanisme de capacité, un jour PP couvre les plages **7h-10h et 17h-20h**. Côté Tempo, la couleur s'applique à la journée tarifaire complète, avec les heures pleines et creuses propres à l'offre.

---

## 4. Jours blancs — seuil RTE 2026-2027

Source : [RTE-Blanc-2627]. Ces coefficients remplacent, pour la saison 2026-2027, le recalage annoncé par la délibération [CRE-2026].

### 4.1 Coefficients

| Coefficient | Valeur | Unité |
|---|---|---|
| A | 92 100 | MW |
| B | 225 | MW par jour écoulé |
| C | 375 | MW par jour restant en stock |

### 4.2 Seuil blanc

```
Seuil_B(j) = A − B × j − C × Stock
           = 92 100 − 225 × j − 375 × Stock        (MW)
```

Le seuil s'exprime directement en MW : il n'y a plus d'étape de normalisation. Il baisse de 225 MW par jour écoulé et de 375 MW par jour restant en stock. Plus le stock est important, plus le tirage d'un blanc est facile.

⚠️ Hypothèses de lecture, à vérifier dans le fichier :

- `j` = numéro du jour dans l'année Tempo (1 = 1er septembre), comme dans l'algorithme historique ;
- `Stock` = jours blancs + rouges restant à tirer (Stock_BR), comme dans l'algorithme historique ;
- grandeur comparée = consommation nette prévisionnelle (consommation − éolien − solaire), moyenne journalière.

Sous ces hypothèses, les ordres de grandeur sont cohérents avec une consommation nette moyenne :

| Date | j | Stock (estimé) | Seuil |
|---|---|---|---|
| 1er septembre | 1 | 65 | ≈ 67 500 MW (aucun blanc possible en pratique) |
| 1er novembre | 62 | 65 | ≈ 53 800 MW |
| 1er janvier | 123 | ≈ 40 | ≈ 49 400 MW |
| 31 mars | 212 | ≈ 10 | ≈ 40 650 MW |

Écart avec la formule historique : celle-ci donnait, convertie en MW, environ 54 690 − 32 × j − 56 × Stock. Le nouveau seuil part de plus haut mais décroît sept fois plus vite dans le temps. Les blancs se concentrent donc davantage au cœur et en fin d'hiver.

### 4.3 Règle

Un jour est **blanc** si toutes les conditions suivantes sont réunies :

- ce n'est pas un dimanche ;
- il n'est pas déjà rouge ;
- il reste des jours blancs en stock ;
- `CN_prev(J) > Seuil_B(j)`.

⚠️ La façon dont le stock intègre les jours rouges tirés par l'algorithme PP n'est pas documentée.

⚠️ L'existence d'un tirage forcé en fin d'année (vidage du stock blanc avant le 31 août) n'est pas documentée.

### 4.4 Formules historiques (pour mémoire, plus utilisées)

Fiche RTE en vigueur de 2014 à 2026, en valeurs normalisées :

```
CN_norm     = (CN − 46050) / 2160
Seuil_BR(j) = 4,00 − 0,015 × j − 0,026 × Stock_BR      (blanc, jusqu'à la saison 2025-2026)
Seuil_R(j)  = 3,15 − 0,010 × j − 0,031 × Stock_R       (rouge, jusqu'au 31/10/2026)
```

L'ancienne contrainte imposait au maximum 5 jours rouges consécutifs. ⚠️ On ne sait pas si cette contrainte survit sous l'algorithme PP : la note RTE n'en parle pas.

---

## 5. Pseudocode consolidé

```text
POUR chaque jour J de l'année Tempo :

  SI J est un dimanche :
      couleur(J) ← BLEU ; CONTINUER

  # --- 1. Canal rouge (PP) ---
  SI eligible_rouge(J) :                  # §3.1
      s ← 22 − Stock_R
      SI ecowatt_orange_ou_rouge(J) ET décision avant J-1 19h :
          PP(J) ← VRAI
          SI ecowatt déclenché après J-1 10h30 avec prévision verte :
              rouge(J) ← FAUX             # PP sans rouge Tempo (§3.4)
          SINON :
              rouge(J) ← VRAI
      SINON SI maintenant < J-2 12h ET pointe_CR_prev_J2(J) > seuil_J2(J, s) :
          rouge(J) ← VRAI
      SINON SI maintenant ≤ J-1 9h30 ET pointe_CR_prev_J1(J) > seuil_J1_ajusté(J, s) :
          rouge(J) ← VRAI
      SINON SI apurement_requis(J) :      # minimum du tunnel en fin de mois
          rouge(J) ← VRAI
      SI rouge(J) :
          couleur(J) ← ROUGE ; Stock_R −= 1 ; Stock_BR −= 1 ; CONTINUER

  # --- 2. Canal blanc (seuil RTE 2026-2027) ---
  SI Stock_blanc > 0 :
      SI CN_prev(J) > 92100 − 225 × j − 375 × Stock_BR :     # MW
          couleur(J) ← BLANC ; Stock_BR −= 1 ; CONTINUER

  # --- 3. Par défaut ---
  couleur(J) ← BLEU
```

---

## 6. Calendrier de publication

| Période | Rouge | Blanc et bleu |
|---|---|---|
| Jusqu'au 31/10/2027 | Tirage PP dès J-2 avant 12h ou J-1 9h30 ; **publication officielle Tempo en J-1 à 10h30** | J-1 à 10h30 |
| À partir du 01/11/2027 | Publication sur la page publique RTE **au plus tard 1h après le tirage PP**, plus des notifications automatiques non engageantes | J-1 à 10h30 (⚠️ inchangé, sauf évolution ultérieure) |

Pendant l'hiver 2026-2027, le jour PP peut donc être connu avant la couleur Tempo officielle. C'est le cas notamment en J-2, via les publications du mécanisme de capacité.

---

## 7. Performances annoncées (RTE, rapportées par la CRE)

| Indicateur | Algorithme PP | Ancien algorithme Tempo |
|---|---|---|
| Efficacité moyenne sur les 4 derniers hivers (énergie des 22 jours tirés / énergie des 22 jours les plus tendus) | 94 % | 95 % |
| Jours d'apurement maximum | 3 | 13 (hiver 2025-2026) |
| Sur 1 400 scénarios prospectifs | 90 % des scénarios au-dessus de 93 % d'efficacité et sous 3 jours d'apurement | — |

---

## 8. Informations manquantes ou à confirmer

1. **Tables de seuils PP 2026-2027** (J-1 et J-2, en MW) publiées par RTE : non récupérées. Elles sont indispensables pour reproduire le tirage rouge.
2. **λ1, λ2 et marge J-2** : non publiés dans la note RTE du 16/09/2026.
3. **Paramètres de l'algorithme blanc** : ✅ coefficients 2026-2027 relevés dans `tableauseuils_tempoblanc_2627.xlsx` (A = 92 100 MW, B = 225 MW/jour, C = 375 MW/jour). ⚠️ Reste à confirmer dans le fichier l'origine de `j`, la définition de `Stock` et la grandeur comparée au seuil.
4. **Définition exacte de la CN pour le blanc** : fenêtre horaire, correction de température éventuelle, prévision utilisée.
5. **Articulation Stock_BR / rouges PP** : non documentée.
6. **Contrainte des 5 rouges consécutifs** : maintenue ou abandonnée ?
7. **24 et 31 décembre côté PP** : ✅ résolu. RTE indique sur sa page « Signaux PP » que ces deux dates sont désormais inéligibles au signal PP et signalées « non-PP », conformément à la délibération [CRE-2026].
8. **Couleur Tempo d'un jour « PP sans rouge »** (cas EcoWatt tardif) : blanc ou bleu selon l'algorithme blanc ? Non précisé.
9. **Blancs sur jours fériés et samedis** : autorisés selon la règle générale (« sauf dimanche »). ⚠️ À confirmer pour les jours fériés.
10. **Vidage du stock blanc en fin d'année Tempo** : règle non documentée.

---

## 9. Implémentation dans l'intégration

Correspondance avec le code (`custom_components/tempo_forecast/`) :

| Sujet | Module |
|---|---|
| Règles calendaires (§1, §3.1 points 1-4) | `calendar_rules.py` |
| Tunnel, courbe guide, apurement, seuil rouge (§3.2-3.3) | `red_channel.py` |
| Seuil blanc 2026-2027 en MW (§4) | `white_channel.py` |
| Simulation séquentielle (§5) | `forecast.py` |
| Pointe horaire et CN 6h→6h à partir des séries RTE | `aggregation.py` |

### 9.1 Seuil rouge heuristique

Les tables PP n'étant pas publiées (§8.1), le seuil sur la pointe de consommation
résiduelle est :

```
seuil(j) = base_mw(mois) × (1 + λ1 × écart + λ2 × signe(écart) × écart²) × (1 + marge si horizon ≥ 2)
écart    = S(j) − S_guide(j)
```

- `S_guide(j)` : interpolation linéaire de la courbe guide (§3.3) au prorata des jours éligibles écoulés dans le mois.
- Valeurs par défaut (`const.py`), **à calibrer** dans les options de l'intégration :
  `base_mw` = 67 400 MW (nov.-janv.), 65 500 (févr.), 63 700 (mars) — recalés sur novembre 2026, 2 rouges seulement (§9.4) ; λ1 = 0,01 ; λ2 = 0,002 ; marge J-2 = 0,2 %.
- Plafond du tunnel atteint ou stock épuisé → pas de rouge. Apurement : si les jours éligibles restants du mois ≤ minimum du tunnel − cumul, le jour est rouge d'office.
- EcoWatt orange ou rouge sur un jour éligible → rouge.

### 9.2 Hypothèses retenues sur les points ouverts (§8)

| Point | Choix |
|---|---|
| §8.3 paramètres blanc | Coefficients RTE 2026-2027 (A = 92 100, B = 225, C = 375 MW), `j` = 1 au 1er septembre, Stock = Stock_BR : confirmé empiriquement sur novembre 2026, à vérifier dans le fichier RTE ⚠️ (1 erreur sur 23 jours, contre 5 avec le stock blanc seul et 3 avec la formule historique) |
| §8.4 définition de la CN | Moyenne horaire 6h→6h (heure de Paris) de conso − éolien − PV |
| §8.5 Stock_BR | Blancs restants + rouges restants |
| §8.6 5 rouges consécutifs | Désactivé par défaut (option) |
| §8.7 24 et 31 décembre | Exclus du rouge |
| §8.8 PP sans rouge | Non modélisé (EcoWatt → rouge) |
| §8.9 blanc les jours fériés/samedis | Autorisé |
| §8.10 vidage du stock blanc | Non modélisé |
| Passage d'année Tempo dans l'horizon | Non géré (stock non réinitialisé au 1er septembre) ; les coefficients blancs 2026-2027 s'appliquent aussi aux saisons suivantes, à rendre saisonniers avant fin août 2027 |

### 9.3 Incertitude

Probabilités issues d'une erreur relative gaussienne de prévision, σ = 2 % (J+1),
2,8 % (J+2, §3.2), puis 3,5 / 4,5 / 5,5 / 6,5 % (J+3 à J+6, extrapolé) :
`p = Φ((valeur − seuil) / (σ × valeur))`, avec p_blanc = (1 − p_rouge) × P(CN > seuil blanc).

σ est élargi en quadrature quand une donnée est dégradée (constantes À CALIBRER) :
`σ = √(σ_h² + σ_enr² + σ_hebdo²)`, σ_enr = 3 % si l'éolien/solaire est extrapolé,
σ_hebdo = 2 % si la consommation vient de la prévision hebdomadaire.

Le **% de confiance** exposé est la probabilité de la couleur retenue (100 % pour une
couleur officielle, un dimanche, un EcoWatt ou un apurement). La **note** (`explain.py`)
détaille en français : verdict, position de la pointe et de la CN par rapport aux seuils,
raison d'une couleur impossible (week-end, férié, plafond du tunnel, stock…), écart à la
courbe guide, couleur alternative (≥ 15 %), qualité des données et échéance.
Un **résumé court** (`confidence_summary`, ≈ 60 caractères) reprend verdict, alternative
et qualité des données, pour un affichage compact.

### 9.4 Recalage (`scripts/calibrate.py`, `calibration.py`)

Pour chaque jour depuis le 1er novembre : pointe et CN reconstituées à partir des
prévisions **D-1** (consommation et ENR), stock et écart à la courbe guide d'après
le calendrier officiel. Les jours rouge-éligibles hors apurement servent à ajuster
`base_mw`, λ1, λ2 (grille ; à erreurs égales, λ les plus proches des défauts, puis
intervalle de séparation le plus large). Les mois sans données reprennent le profil
par défaut remis à l'échelle. La règle blanche est contrôlée (taux d'erreur et
décalage optimal en MW), sans être modifiée.

Premier recalage (30/11/2026, novembre 2026, prévisions D-1) :

| Jour | Couleur | Pointe CR (MW) | Écart guide | Seuil recalé (MW) |
|---|---|---|---|---|
| 26/11 | rouge | 66 823 | −0,85 | 66 738 |
| 27/11 | blanc | 67 389 | +0,1 | 67 477 |
| 30/11 | rouge | 67 573 (prévision intraday) | +0,05 | 67 442 |

Séparation obtenue par le seul ressort de la courbe guide (marge 0,3 %) : très fragile.
Règle blanche : formule historique 3 erreurs sur 23 jours (6 blancs) ; seuil RTE 2026-2027
1 erreur sur 23 (05/11, bleu avec une CN 941 MW au-dessus du seuil), décalage optimal −960 MW
(sans gain : 1 erreur), non appliqué.
