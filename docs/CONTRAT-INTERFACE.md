# Contrat d'interface DEV ↔ DATA

- **Projet :** SAÉ 3.01 « Climat & Cultures » — Équipe 06
- **Version :** v2 (Brouillon)
- **Date :** 10/12/2026
- **Statut :** Brouillon rédigé par DATA (Jalon 4), à valider avec DEV

Ce document définit **ce que DEV et DATA s'échangent** et **comment** : les colonnes, la fonction à appeler, les règles de calcul, les erreurs, la structure de `Fact_Indicateur`, l'identité de l'utilisateur (RGPD), et les jeux de test validés. Si une règle change, on modifie **ce fichier d'abord**, puis le code.

### Historique des versions
| Version | Date | Auteurs | Modifications principales |
|---|---|---|---|
| v1.0 | 12/11/2026 | Équipe 06 | Version initiale du contrat d'interface (J2) |
| v1.1 | 22/11/2026 | Équipe 06 (DATA + DEV) | Uniformisation `code_insee`, alignement structure `Fact_Indicateur` (moyennes par horizon), ajout des cas limites (année sans gel, canicule, multi-années), validation des décisions |
| v1.2 | 24/11/2026 | Équipe 06 (DATA + DEV) | Alignement sur le schéma réel `sae_301` (AlwaysData) : `nom_modele` dans `Dim_Modele`, identifiants numériques (`INT`) pour `id_culture` et `id_modele`, collation `utf8mb4_uca1400_ai_ci` sur `code_insee` et clé étrangère vers `Dim_Commune` |
| v1.3 | 30/11/2026 | Équipe 06 (DATA + DEV) | Alignement Jalon 3 : ajout de `Dim_Temps` (4 horizons) et des 7 modèles dans `Dim_Modele`, ajout de `id_fait` (`AUTO_INCREMENT`) en clé primaire de `Fact_Indicateur`, sortie de `id_session` de la clé primaire (conservé en colonne indexée) et persistance transactionnelle (`DELETE` puis `INSERT`) |
| v1.4 | 05/12/2026 | Équipe 06 (DATA) | Alignement sur le code et la base livrés au Jalon 3 : `id_utilisateur` en `VARCHAR(50)` comme dans `Script_v3.sql` ; ajout de la chaîne `calculer_et_enregistrer` (`data/chaine.py`) et de la ligne d'appel unique pour DEV ; paramètre facultatif `dims` ; décision 9 et limite connue sur la clé d'unicité sans `id_session` |
| v2 | 10/12/2026 | Équipe 06 (DATA) | **Brouillon J4 :** ajout de `facteur_limitant` sur `viabilite`, de la fourchette multi-modèles (incertitude), et mise à jour de la clé d'unicité de `Fact_Indicateur` (RGPD, décision 9) ; `id_session` devient `NOT NULL` ; **verdict du bilan hydrique en écarts-types par rapport à la référence 1991-2020** (décision 10), nouvelle table `Ref_Bilan_Hydrique` et nouvelle méthode `lire_reference_bilan` de `dims` ; **les 2 modèles climatiques utilisés sont fixés** : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4` (décision 11) ; suite aux retours de DEV : `facteur_limitant` en liste et toujours présent (décision 12), fonction `calculer_fourchette` avec exemple de résultat et règle de verdict en cas de désaccord (décision 13), code d'erreur `MODELES_INVALIDES`, tableau des seuils par culture, tests 19 à 27 ; après la validation de DEV (10/12) : repli sur un seul modèle (décision 14), `jours_gel` viable sous 1 jour par an (décision 15, proposé), ordre de déploiement du SQL (partie E), script `verifier_modeles`, tests 28 à 30 |

---

## Le principe : qui fait quoi, dans quel ordre

```
Utilisateur choisit : commune (code_insee) + culture + horizon
        │
        ▼
 DEV : client API ──► demande la météo à Open-Meteo
        │
        ▼
 Série climatique (tableau JSON, format de la partie A)
        │
        ▼
 DATA : fonction calculer_indicateur(...)          (partie C)
        │   lit dans la base : les seuils sourcés de la culture (Dim_Culture)
        │                      et la latitude de la commune (Dim_Commune)
        ▼
 Résultat (format de la partie B)  ou  Erreur (partie D)
        │
        ▼
 DEV : enregistre dans Fact_Indicateur (partie E) + affiche à l'utilisateur
```

---

## Ce que le contrat suppose dans la base

La base de données partagée est déployée sur **AlwaysData** (MySQL). Les valeurs de `Dim_Culture` sont strictement alignées avec le référentiel sourcé (instituts et dates de référence).

| Dimension | Colonnes utilisées | Remarque |
|---|---|---|
| `Dim_Culture` | `id_culture` (`INT`), `code_culture` (`VARCHAR`), `nom_culture`, `t_base_c`, `plafond_gdd_c`, `gdd_maturite_cj`, `seuil_gel_c`, `seuil_stress_thermique_c`, `besoin_eau_mm` | `id_culture` est la clé primaire entière ; `code_culture` porte l'identifiant métier passé dans l'appel (`ble_tendre`, `mais_grain`, `tournesol`, `vigne`, `pomme_de_terre`, `olivier`). `plafond_gdd_c` vaut `30` pour le maïs et `null` pour les autres cultures. `gdd_maturite_cj` peut être `null` (ex. olivier). |
| `Dim_Commune` | `code_insee`, `nom_commune`, `latitude`, `longitude` | `code_insee` en `VARCHAR(5)` (10 communes du périmètre MVP, certains codes commencent par `0`). La latitude (en degrés décimaux, nord positif) sert au calcul de l'ET0. |
| `Dim_Modele` | `id_modele` (`INT`), `nom_modele` | `id_modele` est en `INT` ; `nom_modele` contient les 7 modèles climatiques de la Climate Change API d'Open-Meteo (`CMCC_CM2_VHR4`, `FGOALS_f3_H`, `HiRAM_SIT_HR`, `MRI_AGCM3_2_S`, `EC_Earth3P_HR`, `MPI_ESM1_2_XR`, `NICAM16_8S`). **Seuls 2 sont utilisés : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`** (décision 11, partie C). |
| `Dim_Temps` | `id_temps` (`INT`), `horizon`, `annee_debut`, `annee_fin` | Contient les 4 horizons du projet : `reference` (`1991-2020`), `2030` (`2021-2030`), `2040` (`2031-2040`) et `2050` (`2041-2050`). |
| `Ref_Bilan_Hydrique` | `code_insee`, `id_modele`, `bilan_moyen_mm`, `ecart_type_mm`, `nb_annees`, `date_calcul` | Une ligne par commune et par modèle : bilan hydrique moyen de `1991-2020` et son écart-type d'une année à l'autre. Précalculée par `python -m scripts.precalculer_references` ; sert au verdict du `bilan_hydrique` (partie C). |

Identifiants métier des cultures (`code_culture`) : texte en minuscules, sans accent (`ble_tendre`, `mais_grain`, `tournesol`, `vigne`, `pomme_de_terre`, `olivier`).

---

## Partie A — La série climatique (DEV → DATA)

Une ligne = un jour pour une commune et un modèle donnés.

| Colonne | Type | Exemple | Unité / règle | Nom dans l'API Open-Meteo |
|---|---|---|---|---|
| `code_insee` | texte | `"51454"` | Code INSEE. **Texte**, pas nombre : certains codes commencent par 0 (ex. `"01001"`). | (donné par DEV) |
| `date` | texte | `"2050-04-12"` | AAAA-MM-JJ | `time` |
| `t_min` | nombre décimal ou `null` | `-1.2` | °C | `temperature_2m_min` |
| `t_max` | nombre décimal ou `null` | `18.4` | °C | `temperature_2m_max` |
| `t_moy` | nombre décimal ou `null` | `8.6` | °C | `temperature_2m_mean` |
| `precip` | nombre décimal ou `null` | `3.5` | mm (jamais négatif) | `precipitation_sum` |

**Règles**
- **Valeur manquante :** on écrit `null`. **Jamais `0`**, car `0 °C` est une vraie température et `0 mm` est une absence de pluie réelle.
- Une série ne contient qu'**une seule commune** (`code_insee`), **un seul modèle climatique**, et **aucune date en double**. Sinon : erreur `SERIE_INVALIDE`.
- DEV demande à l'API les années de la période de l'horizon (voir partie C). DATA ne garde de toute façon que les lignes de cette période.
- La colonne `t_moy` est conservée (format standardisé) mais **les 4 indicateurs ne l'utilisent pas** : ils partent de `t_min`, `t_max` et `precip`.
- L'ET0 éventuellement fournie par l'API est **ignorée** : DATA la recalcule systématiquement avec la formule de Hargreaves-Samani, afin d'assurer l'homogénéité entre tous les modèles.

**Format d'échange : JSON** (décision 1). Exemple :

```json
[
  { "code_insee": "51454", "date": "2050-04-12", "t_min": -1.2, "t_max": 18.4, "t_moy": 8.6, "precip": 3.5 },
  { "code_insee": "51454", "date": "2050-04-13", "t_min":  0.5, "t_max": 20.1, "t_moy": 9.8, "precip": 0.0 },
  { "code_insee": "51454", "date": "2050-04-14", "t_min": null, "t_max": 19.0, "t_moy": null, "precip": 1.2 }
]
```

---

## Partie B — Le résultat (DATA → DEV)

Un résultat = **un indicateur agrégé (moyenne annuelle sur l'horizon)**, pour une commune, une culture, un horizon, un modèle et un utilisateur.

| Champ | Type | Exemple | Valeurs possibles / règle |
|---|---|---|---|
| `id_session` | texte | `"a3f9c2e17b4d4a0e9c1d5b7f2e8a6c30"` | recopié de la demande (partie E) |
| `id_utilisateur` | texte ou `null` | `null` | recopié de la demande ; `null` si le visiteur n'est pas connecté |
| `code_insee` | texte | `"51454"` | le même que dans la série |
| `id_culture` | texte | `"vigne"` | un identifiant de `Dim_Culture` |
| `horizon` | texte | `"2050"` | `"2030"`, `"2040"`, `"2050"` ou `"reference"` |
| `modele` | texte | `"MRI_AGCM3_2_S"` | un modèle de `Dim_Modele` ; les 2 modèles utilisés sont `"MRI_AGCM3_2_S"` et `"CMCC_CM2_VHR4"` (partie C, « Incertitude ») |
| `periode` | texte | `"2041-2050"` | les années réellement visées (partie C) |
| `indicateur` | texte | `"jours_gel"` | `"jours_gel"`, `"gdd"`, `"stress_thermique"`, `"bilan_hydrique"`, `"viabilite"` |
| `valeur` | nombre décimal ou `null` | `2.0` | **moyenne par année** sur la période ; `null` pour `viabilite` |
| `unite` | texte ou `null` | `"jours"` | `"jours"`, `"°C·j"`, `"mm"` ; `null` pour `viabilite` |
| `verdict` | texte ou `null` | `"a_risque"` | `"viable"`, `"a_risque"`, `"non_viable"` ou `null` (partie C) |
| `facteur_limitant` | liste de textes ou `null` | `["gdd", "bilan_hydrique"]` | **Toujours présent** (le résultat a donc 14 champs). Pour `viabilite` : la **liste** des indicateurs dont le verdict est le plus défavorable, dans l'ordre `jours_gel`, `gdd`, `stress_thermique`, `bilan_hydrique`, même s'il n'y en a qu'un (`["gdd"]`) ; `null` si tous les indicateurs évalués sont `viable` ou `null`. Pour les 4 autres indicateurs : toujours `null`. N'est **pas** enregistré dans `Fact_Indicateur` (aucune colonne) : il est recalculé à chaque appel. |
| `nb_annees` | nombre entier | `1` | nombre d'années qui ont au moins un jour valide dans la fenêtre |
| `nb_jours_ignores` | nombre entier | `0` | jours de la fenêtre écartés à cause d'une valeur `null` |

Exemple :

```json
{
  "id_session": "a3f9c2e17b4d4a0e9c1d5b7f2e8a6c30",
  "id_utilisateur": null,
  "code_insee": "51454",
  "id_culture": "vigne",
  "horizon": "2050",
  "modele": "MRI_AGCM3_2_S",
  "periode": "2041-2050",
  "indicateur": "jours_gel",
  "valeur": 2.0,
  "unite": "jours",
  "verdict": "a_risque",
  "facteur_limitant": null,
  "nb_annees": 1,
  "nb_jours_ignores": 0
}
```

Exemple pour `viabilite` (deux indicateurs au même pire verdict) :

```json
{
  "id_session": "a3f9c2e17b4d4a0e9c1d5b7f2e8a6c30",
  "id_utilisateur": null,
  "code_insee": "51454",
  "id_culture": "vigne",
  "horizon": "2050",
  "modele": "MRI_AGCM3_2_S",
  "periode": "2041-2050",
  "indicateur": "viabilite",
  "valeur": null,
  "unite": null,
  "verdict": "non_viable",
  "facteur_limitant": ["gdd", "bilan_hydrique"],
  "nb_annees": 10,
  "nb_jours_ignores": 0
}
```

---

## Partie C — Comment DEV appelle DATA, et comment DATA calcule

### L'appel

```python
calculer_indicateur(serie, id_culture, indicateur, horizon, modele, identite) -> dict
```

| Paramètre | Ce que c'est | Exemple |
|---|---|---|
| `serie` | la série climatique (partie A) | le tableau JSON / liste de dictionnaires |
| `id_culture` | la culture choisie | `"vigne"` |
| `indicateur` | l'indicateur voulu | `"jours_gel"` |
| `horizon` | l'horizon voulu | `"2050"` |
| `modele` | le modèle qui a fourni la série (`"MRI_AGCM3_2_S"` ou `"CMCC_CM2_VHR4"`) | `"MRI_AGCM3_2_S"` |
| `identite` | l'utilisateur (partie E) | `{ "id_session": "a3f9…", "id_utilisateur": null }` |

DEV **ne passe pas** les seuils de la culture ni la latitude : la fonction les lit directement en base dans `Dim_Culture` et `Dim_Commune`. Les identifiants de connexion AlwaysData sont stockés uniquement dans un fichier `.env` local **exclu de Git** (`.gitignore`).

### La chaîne complète : calcul puis enregistrement (`data/chaine.py`)

Depuis le Jalon 3, DEV n'appelle plus `calculer_indicateur` indicateur par indicateur : il appelle **une seule fonction**, fournie par DATA :

```python
calculer_et_enregistrer(serie, code_culture, horizon, modele, id_session, id_utilisateur=None) -> dict
```

Elle calcule les 5 résultats (`jours_gel`, `gdd`, `stress_thermique`, `bilan_hydrique`, `viabilite`), enregistre chaque résultat valide dans `Fact_Indicateur` en appelant `enregistrer_fact_indicateur` (`models/db.py`, côté DEV : transaction `DELETE` puis `INSERT` de la partie E), et renvoie un dictionnaire `{indicateur: résultat}` au format de la partie B. Un résultat qui contient la clé `erreur` (partie D) n'est **pas** enregistré. Si l'enregistrement échoue (base indisponible), l'exception remonte : le contrôleur doit l'attraper et afficher « service momentanément indisponible ». Le code exact à placer dans `controllers/carte.py` est dans `docs/LIGNE-APPEL-DATA.md`.

`calculer_indicateur` accepte aussi un 7ᵉ paramètre facultatif, `dims`, réservé aux tests : sans lui, les seuils, la latitude et la référence du bilan hydrique sont lus dans la base. Un objet `dims` fournit `lire_culture(code_culture)`, `lire_commune(code_insee)`, `modele_existe(nom_modele)` et `lire_reference_bilan(code_insee, nom_modele)` (renvoie `{"bilan_moyen_mm": …, "ecart_type_mm": …}` ou `None`).

### La période : que veut dire « horizon 2050 » ?

| `horizon` | `periode` (années prises en compte) |
|---|---|
| `"2030"` | 2021-2030 |
| `"2040"` | 2031-2040 |
| `"2050"` | 2041-2050 |
| `"reference"` | 1991-2020 (normale OMM de référence) |

Pour comparer un horizon futur au passé récent, DEV appelle la fonction **deux fois** : une fois avec l'horizon cible, une fois avec `"reference"`. Le **verdict** du `bilan_hydrique` n'a pas besoin de cet appel : il lit lui-même la référence dans `Ref_Bilan_Hydrique` (voir « Le verdict »).

### La fenêtre

Pour la version MVP, **tous les indicateurs** comptent les jours du **1er avril au 31 octobre** (saison de croissance), pour toutes les cultures. Les jours hors de cette fenêtre sont filtrés sans être comptés dans `nb_jours_ignores`.

### Les règles de calcul

Pour chaque année de la période ayant au moins un jour valide dans la fenêtre, on calcule le total annuel sur la fenêtre. La `valeur` du résultat est la **moyenne arithmétique de ces totaux annuels** (`somme_totaux_annuels / nb_annees`).

**Décision explicite sur les comparaisons aux seuils :**
- **Gel :** inégalité **stricte** (`t_min < seuil_gel_c`). Une journée dont `t_min == seuil_gel_c` n'est **pas** comptée comme un jour de gel.
- **Stress thermique :** inégalité **stricte** (`t_max > seuil_stress_thermique_c`). Une journée dont `t_max == seuil_stress_thermique_c` n'est **pas** comptée comme un jour de stress.

| Indicateur | Contribution d'un jour | Jour ignoré si | Unité | Source de la règle |
|---|---|---|---|---|
| `jours_gel` | `1` si `t_min < seuil_gel_c` (strictement), sinon `0` | `t_min` est `null` | `jours` | amorçage DATA, décision d'équipe |
| `stress_thermique` | `1` si `t_max > seuil_stress_thermique_c` (strictement), sinon `0` | `t_max` est `null` | `jours` | amorçage DATA, décision d'équipe |
| `gdd` | `max( (t_min + min(t_max, plafond)) / 2 − t_base_c , 0 )` ; si `plafond_gdd_c` est `null`, on prend `t_max` | `t_min` ou `t_max` est `null`, ou `t_max < t_min` | `°C·j` | formule DRIAS / projet ORACLE |
| `bilan_hydrique` | `precip − ET0` | `t_min`, `t_max` ou `precip` est `null`, ou `t_max < t_min` | `mm` | amorçage DATA ; ET0 : Hargreaves-Samani (FAO-56) |

**ET0 par Hargreaves-Samani :**
`ET0 = 0,0023 × (Tmoy + 17,8) × √(t_max − t_min) × Ra`, avec `Tmoy = (t_min + t_max) / 2` et `Ra` le rayonnement extraterrestre en mm/jour (calculé à partir de la latitude de la commune et du jour julien selon la formule FAO-56). Si `ET0 < 0`, on la ramène à `0`.

### Le verdict

Chaque indicateur reçoit un verdict calculé à partir de sa `valeur` (moyenne annuelle). Ces seuils constituent la règle MVP validée par le pôle DATA :

| Indicateur | `viable` | `a_risque` | `non_viable` |
|---|---|---|---|
| `jours_gel` | `valeur < 1` | `1 <= valeur <= 3` | `valeur > 3` |
| `stress_thermique` | `valeur <= 5` | `5 < valeur <= 15` | `valeur > 15` |
| `gdd` | `valeur >= gdd_maturite_cj` | `0.90 * gdd_maturite_cj <= valeur < gdd_maturite_cj` | `valeur < 0.90 * gdd_maturite_cj` |
| `bilan_hydrique` | `aggravation < 0.75 × σ` | `0.75 × σ <= aggravation <= 1.5 × σ` | `aggravation > 1.5 × σ` |

- Si `gdd_maturite_cj` est `null` (ex. olivier), le verdict du `gdd` est `null`.
- **Verdict du `jours_gel` (v2, décision 15, proposé) :** `valeur` est une moyenne par année. `viable` sous `1` jour de gel par an en moyenne : un seul jour de gel en 10 ans (`0.1` jour par an) est donc `viable`. `a_risque` de `1` à `3` jours inclus, `non_viable` au-delà. La règle précédente (`viable` seulement à `0`) classait `a_risque` le moindre jour de gel.
- **Verdict du `bilan_hydrique` (v2, décision 10) :** il juge l'**aggravation** du bilan par rapport à la référence `1991-2020`, et non la taille du déficit.
  - `aggravation = bilan_moyen_mm − valeur` (en mm, `bilan_moyen_mm` lu dans `Ref_Bilan_Hydrique`). Positif = plus sec que la référence ; négatif = plus humide, donc `viable`.
  - `σ = ecart_type_mm` : écart-type d'échantillon (division par `n − 1`) des bilans annuels de `1991-2020`, c'est-à-dire la variation normale d'une année à l'autre.
  - Les seuils `0.75 σ` et `1.5 σ` sont inclus dans `a_risque` ; ils sont un choix de l'équipe, sans source externe.
  - Horizon `"reference"` : le verdict est toujours `viable` (rien ne s'aggrave par rapport à soi-même) et la table n'est pas lue.
  - Pas de ligne `Ref_Bilan_Hydrique` pour la commune et le modèle, ou `σ <= 0` : le verdict est `null` (pas d'erreur) ; `viabilite` ignore alors ce verdict, comme pour le `gdd` de l'olivier.
  - Le verdict ne dépend ni de la culture ni de `besoin_eau_mm`. La `valeur` en mm reste affichée : un gros déficit qui ne s'aggrave pas est `viable`.
- `viabilite` : la fonction évalue les 4 indicateurs et retourne **le verdict le plus défavorable** (`non_viable` > `a_risque` > `viable`). Pour `viabilite`, `valeur` et `unite` valent `null`, et `nb_jours_ignores` est le maximum des quatre.
- **Facteur limitant (`facteur_limitant`, v2, décision 12) :** pour `viabilite`, c'est la **liste** des indicateurs dont le verdict est égal au verdict le plus défavorable (ex. `["gdd", "bilan_hydrique"]`, ou `["gdd"]` s'il n'y en a qu'un). Les indicateurs au verdict `null` ne sont jamais cités. `null` si tous les indicateurs évalués sont `viable` ou `null`. Pour `jours_gel`, `gdd`, `stress_thermique` et `bilan_hydrique`, le champ vaut toujours `null`.

### Les seuils utilisés (pour expliquer chaque verdict)

Il y a deux sortes de seuils : les **paramètres de chaque culture** (ils décident ce qu'on compte) et les **limites du verdict** (elles sont les mêmes pour toutes les cultures). DEV peut s'en servir pour écrire l'explication d'un verdict.

**1. Paramètres par culture** (valeurs actuelles de `Script_v3.sql` ; si une valeur change en base, ce tableau doit changer aussi)

| `code_culture` | `seuil_gel_c` : jour de gel si `t_min <` | `seuil_stress_thermique_c` : jour de stress si `t_max >` | `t_base_c` | `plafond_gdd_c` | `gdd_maturite_cj` |
|---|---|---|---|---|---|
| `ble_tendre` | `-4 °C` | `25 °C` | `0 °C` | aucun | `2150 °C·j` |
| `mais_grain` | `0 °C` | `35 °C` | `6 °C` | `30 °C` | `1600 °C·j` |
| `tournesol` | `-1 °C` | `34 °C` | `6 °C` | aucun | `1550 °C·j` |
| `vigne` | `-2 °C` | `35 °C` | `10 °C` | aucun | `1300 °C·j` |
| `pomme_de_terre` | `-2 °C` | `28 °C` | `6 °C` | aucun | `1500 °C·j` |
| `olivier` | `-8 °C` | `40 °C` | `10 °C` | aucun | aucun (donc pas de verdict `gdd`) |

La colonne `besoin_eau_mm` existe toujours dans `Dim_Culture`, mais le verdict ne l'utilise plus (décision 10).

**2. Limites du verdict** (identiques pour toutes les cultures)

| Indicateur | `viable` | `a_risque` | `non_viable` | Origine |
|---|---|---|---|---|
| `jours_gel` | moins de `1` jour | de `1` à `3` jours (inclus) | plus de `3` jours | choix de l'équipe (décision 15, proposé), sans source externe |
| `stress_thermique` | jusqu'à `5` jours | de `5` (exclu) à `15` jours | plus de `15` jours | choix de l'équipe, sans source externe |
| `gdd` | au moins `gdd_maturite_cj` | de `90 %` (inclus) à `100 %` (exclu) de `gdd_maturite_cj` | moins de `90 %` de `gdd_maturite_cj` | choix de l'équipe, sans source externe |
| `bilan_hydrique` | aggravation sous `0.75 σ` | de `0.75 σ` à `1.5 σ` (inclus) | au-delà de `1.5 σ` | choix de l'équipe (décision 10), sans source externe |

**Exemple de phrase d'explication** (vigne, `jours_gel` = `2.0`) : « 2 jours de gel par an en moyenne (`t_min` sous `-2 °C`) : à risque. Viable sous 1 jour par an, non viable au-delà de 3. »

**Révision demandée par le prof (maïs à Toulouse) :** faite, voir la décision 10 et les tests 14 à 18 (partie F). Le maïs à Toulouse n'est plus `non_viable` dès la référence.

### Incertitude : fourchette entre modèles (v2)

Pour rendre visible l'incertitude des projections climatiques sur les courbes et les cartes, chaque combinaison `(code_insee, id_culture, horizon)` est calculée avec **2 modèles climatiques**, toujours les mêmes (décision 11) :

| Rôle | `nom_modele` (à recopier **tel quel**, majuscules et `_` compris) | Remarque |
|---|---|---|
| Modèle 1 | `MRI_AGCM3_2_S` | Modèle par défaut : c'est celui que `controllers/carte.py` utilise aujourd'hui. |
| Modèle 2 | `CMCC_CM2_VHR4` | À ajouter à côté du premier. |

**Vérification des données : ☐ à faire avant la validation.** D'après la page de documentation d'Open-Meteo, les 2 modèles fournissent les températures et les précipitations. Il reste à vérifier qu'ils répondent pour nos 10 communes : DATA lance `python -m scripts.verifier_modeles` (n'écrit rien en base : une ligne par commune, modèle et horizon, avec les jours reçus, la part de jours inutilisables dans la fenêtre et `OK`, `A VERIFIER` ou `ECHEC`) et note le résultat ici. **Résultat : ☐ pas encore lancé.**

Ce que DEV doit savoir pour ne pas se tromper :

- **Seuls ces 2 modèles sont utilisés.** Les 5 autres lignes de `Dim_Modele` (`FGOALS_f3_H`, `HiRAM_SIT_HR`, `EC_Earth3P_HR`, `MPI_ESM1_2_XR`, `NICAM16_8S`) existent dans la base mais ne sont ni calculées ni précalculées. Avec la fonction à un seul modèle, en demander un autre ne donne **pas** d'erreur `MODELE_INCONNU` (il existe dans `Dim_Modele`), mais le verdict du `bilan_hydrique` vaut `null`, faute de ligne dans `Ref_Bilan_Hydrique`.
- **Chaque série doit venir du modèle qui porte son nom.** La série ne contient pas le nom du modèle : DATA ne peut pas détecter une erreur, et le résultat serait enregistré sous le mauvais modèle sans aucun message. C'est DEV qui s'en assure.
- **Base (`Fact_Indicateur`) :** chaque modèle est enregistré séparément avec son propre `id_modele`. DATA ne fait **jamais** de moyenne des 2 modèles dans la base.
- **Chaque modèle est comparé à sa propre référence :** l'aggravation du `bilan_hydrique` d'un modèle se calcule avec `Ref_Bilan_Hydrique` de ce même modèle (partie C), jamais avec celle de l'autre.
- **Les 2 valeurs peuvent différer :** c'est normal, c'est justement l'incertitude qu'on veut montrer. Ce n'est pas une erreur de calcul.
- **Précalcul à lancer pour les 2 modèles :** `python -m scripts.precalculer_references MRI_AGCM3_2_S CMCC_CM2_VHR4` (compter 5 à 15 minutes par modèle ; on peut le relancer).

#### La fonction à appeler

```python
calculer_fourchette(series_par_modele, code_culture, horizon, id_session, id_utilisateur=None) -> dict
```

| Paramètre | Ce que c'est | Exemple |
|---|---|---|
| `series_par_modele` | un dictionnaire `{nom_modele: série}` avec **exactement** les 2 clés `"MRI_AGCM3_2_S"` et `"CMCC_CM2_VHR4"`. Chaque série est au format de la partie A, pour la même commune et la même période d'horizon, et vient du modèle de sa clé. | `{"MRI_AGCM3_2_S": serie_mri, "CMCC_CM2_VHR4": serie_cmcc}` |
| `code_culture` | la culture choisie | `"vigne"` |
| `horizon` | l'horizon voulu | `"2050"` |
| `id_session` | l'identifiant de session (partie E) | `"a3f9…"` |
| `id_utilisateur` | `None` si le visiteur n'est pas connecté | `None` |

La fonction fait trois choses : elle calcule les 5 indicateurs pour **chaque** modèle (mêmes règles que `calculer_indicateur`), elle enregistre dans `Fact_Indicateur` une ligne par modèle et par indicateur (avec `enregistrer_fact_indicateur`, comme `calculer_et_enregistrer`), puis elle renvoie la fourchette. `calculer_et_enregistrer` ne change pas : elle reste la fonction à un seul modèle. Côté DEV : **2 appels à l'API** (un par modèle), puis **1 appel** à `calculer_fourchette` :

```python
resultats = calculer_fourchette({"MRI_AGCM3_2_S": serie_mri, "CMCC_CM2_VHR4": serie_cmcc},
                                choix["culture"], choix["horizon"], obtenir_id_session())
```

#### Le résultat

`calculer_fourchette` renvoie un dictionnaire `{indicateur: résultat}` avec les 5 indicateurs. Chaque résultat contient :

| Champ | Type | Règle |
|---|---|---|
| `indicateur` | texte | `"jours_gel"`, `"gdd"`, `"stress_thermique"`, `"bilan_hydrique"` ou `"viabilite"` |
| `unite` | texte ou `null` | comme dans la partie B (`null` pour `viabilite`) |
| `min` | nombre décimal ou `null` | la plus petite des 2 `valeur` ; `null` pour `viabilite` |
| `max` | nombre décimal ou `null` | la plus grande des 2 `valeur` ; `null` pour `viabilite` |
| `verdict` | texte ou `null` | **le plus défavorable des 2 verdicts** (`non_viable` > `a_risque` > `viable`) ; `null` seulement si les 2 verdicts sont `null` |
| `accord` | booléen | `true` si les 2 verdicts sont identiques (`null` compris), sinon `false` |
| `facteur_limitant` | liste ou `null` | pour `viabilite` : les indicateurs responsables, pris dans le ou les modèles dont le verdict est égal à `verdict`, sans doublon, dans l'ordre de la partie B ; `null` pour les 4 autres indicateurs |
| `par_modele` | dictionnaire | `{nom_modele: résultat complet de la partie B}` pour chacun des 2 modèles |

Exemple (les 5 indicateurs sont toujours présents ; on n'en montre que 2). Ici `jours_gel` : MRI trouve `2.0` jour (`a_risque`), CMCC trouve `0.0` jour (`viable`) ; `viabilite` : MRI est `non_viable` à cause du `gdd`, CMCC est `a_risque` à cause de `jours_gel` et du `bilan_hydrique`.

```json
{
  "jours_gel": {
    "indicateur": "jours_gel",
    "unite": "jours",
    "min": 0.0,
    "max": 2.0,
    "verdict": "a_risque",
    "accord": false,
    "facteur_limitant": null,
    "par_modele": {
      "MRI_AGCM3_2_S": {
        "id_session": "a3f9c2e17b4d4a0e9c1d5b7f2e8a6c30", "id_utilisateur": null,
        "code_insee": "51454", "id_culture": "vigne", "horizon": "2050",
        "modele": "MRI_AGCM3_2_S", "periode": "2041-2050", "indicateur": "jours_gel",
        "valeur": 2.0, "unite": "jours", "verdict": "a_risque", "facteur_limitant": null,
        "nb_annees": 10, "nb_jours_ignores": 0
      },
      "CMCC_CM2_VHR4": {
        "id_session": "a3f9c2e17b4d4a0e9c1d5b7f2e8a6c30", "id_utilisateur": null,
        "code_insee": "51454", "id_culture": "vigne", "horizon": "2050",
        "modele": "CMCC_CM2_VHR4", "periode": "2041-2050", "indicateur": "jours_gel",
        "valeur": 0.0, "unite": "jours", "verdict": "viable", "facteur_limitant": null,
        "nb_annees": 10, "nb_jours_ignores": 0
      }
    }
  },
  "viabilite": {
    "indicateur": "viabilite",
    "unite": null,
    "min": null,
    "max": null,
    "verdict": "non_viable",
    "accord": false,
    "facteur_limitant": ["gdd"],
    "par_modele": {
      "MRI_AGCM3_2_S": { "indicateur": "viabilite", "valeur": null, "verdict": "non_viable", "facteur_limitant": ["gdd"], "…": "les autres champs de la partie B" },
      "CMCC_CM2_VHR4": { "indicateur": "viabilite", "valeur": null, "verdict": "a_risque", "facteur_limitant": ["jours_gel", "bilan_hydrique"], "…": "les autres champs de la partie B" }
    }
  }
}
```

#### Quel verdict afficher quand les modèles ne sont pas d'accord

- **On affiche `verdict`** : le plus défavorable des 2, par prudence (même logique que `viabilite`). On ne fait jamais de « moyenne » de verdicts.
- Si `accord` vaut `false` : DEV ajoute la mention « les modèles ne sont pas d'accord » et montre le verdict de chaque modèle (`par_modele[nom_modele]["verdict"]`). Si `accord` vaut `true` : pas de mention.
- Si un seul des 2 verdicts est `null` (ex. pas de référence pour ce modèle) : `accord` vaut `false` et `verdict` est celui de l'autre modèle.
- `min` et `max` servent à dessiner la fourchette sur les courbes ; si `min == max`, la fourchette est réduite à un point.

#### Les erreurs de la fourchette

- Si `series_par_modele` n'a pas exactement les 2 clés ci-dessus : la fonction renvoie `{ "erreur": "MODELES_INVALIDES", "message": "…" }` (partie D) et n'enregistre rien.
- Pour un indicateur donné, si l'un des 2 modèles renvoie une erreur de la partie D (ex. `DONNEES_INSUFFISANTES` pour un des modèles), l'entrée de cet indicateur est cette erreur (`{ "erreur": …, "message": … }`, le message contient le nom du modèle) et cet indicateur n'est enregistré pour **aucun** des 2 modèles. Les autres indicateurs ne sont pas touchés.


#### Si un des 2 appels à l'API échoue (décision 14)

Si l'API ne répond pas pour **un seul** des 2 modèles (délai dépassé ou erreur HTTP, après les nouvelles tentatives du client) :

- DEV n'appelle **pas** `calculer_fourchette`. Il appelle `calculer_et_enregistrer` (fonction à un seul modèle, partie C) avec la série du modèle qui a répondu et son nom dans `modele`.
- Il affiche les résultats de ce modèle comme d'habitude (format de la partie B), **sans** fourchette (il n'y a ni `min`, ni `max`, ni `accord`), avec la mention « un seul modèle disponible » (idéalement suivie du nom du modèle).
- Seul ce modèle est enregistré dans `Fact_Indicateur` ; les lignes de l'autre modèle ne sont ni créées ni modifiées.
- Si les **2** appels échouent : DEV affiche « données indisponibles » (partie D).
- DEV ne doit jamais appeler `calculer_fourchette` avec une seule série : la fonction renvoie l'erreur `MODELES_INVALIDES`.
---

## Partie D — Les erreurs

Si le calcul ne peut pas aboutir, la fonction retourne un objet d'erreur normalisé :

```json
{ "erreur": "CULTURE_INCONNUE", "message": "La culture 'riz' n'existe pas dans Dim_Culture." }
```

| Code | Condition de déclenchement | Action côté DEV |
|---|---|---|
| `IDENTITE_MANQUANTE` | `id_session` absent ou vide | corrige son appel |
| `INDICATEUR_INCONNU` | `indicateur` absent de la liste autorisée | corrige son appel |
| `HORIZON_INCONNU` | `horizon` différent de `"2030"`, `"2040"`, `"2050"`, `"reference"` | corrige son appel |
| `CULTURE_INCONNUE` | `id_culture` absent de `Dim_Culture` | affiche un message d'erreur |
| `MODELE_INCONNU` | `modele` absent de `Dim_Modele` | affiche un message d'erreur |
| `MODELES_INVALIDES` | `series_par_modele` n'a pas exactement les 2 clés `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4` (fonction `calculer_fourchette` seulement) | corrige son appel |
| `COMMUNE_INCONNUE` | `code_insee` absent de `Dim_Commune` | affiche un message d'erreur |
| `SERIE_VIDE` | aucune ligne fournie, ou aucune ligne dans la période et la fenêtre | affiche « données indisponibles » |
| `SERIE_INVALIDE` | plusieurs communes, date en double, ou format de date invalide | corrige le prétraitement API |
| `DONNEES_INSUFFISANTES` | plus de 50 % des jours de la fenêtre sont inutilisables (`null`) | affiche un avertissement à l'utilisateur |

Si **l'API Open-Meteo** échoue (timeout, erreur HTTP), DEV n'appelle pas `calculer_indicateur` et affiche « données indisponibles ».

---
### Correspondance avec les clés techniques

La fonction `calculer_indicateur()` manipule des identifiants métier sous forme de texte :

- code_culture (ex. `"vigne"`)
- modele (ex. `"MRI_AGCM3_2_S"`)
- horizon (ex. `"2050"`)

Le résultat retourné par DATA conserve ces identifiants métier afin de rester lisible et indépendant de la structure physique de la base.

Avant l'enregistrement dans `Fact_Indicateur`, DEV effectue la résolution des clés techniques à partir des dimensions :

| Identifiant métier | Clé technique |
|-------------------|---------------|
| code_culture | id_culture |
| modele | id_modele |
| horizon | id_temps |

Cette résolution est réalisée en consultant :

- `Dim_Culture`
- `Dim_Modele`
- `Dim_Temps`

Ainsi :

```text
"vigne" → id_culture = 1
"MRI_AGCM3_2_S" → id_modele = 3
"2050" → id_temps = 4
```

(valeurs données à titre d'exemple)

DATA manipule les identifiants métier ; DEV est responsable de la conversion vers les clés techniques nécessaires à l'enregistrement dans la base de données.

---

## Partie E — Structure de `Fact_Indicateur`, identité RGPD et persistance

### Granularité de `Fact_Indicateur`
Conformément au schéma en étoile, **une ligne de `Fact_Indicateur` stocke le résultat agrégé (moyenne annuelle sur l'horizon) d'un indicateur**, et **non** des valeurs ou booléens journaliers.
La clé primaire technique est `id_fait` (`AUTO_INCREMENT`). L'unicité métier est assurée sur `(id_session, code_insee, id_culture, id_modele, id_temps, indicateur)` afin d'isoler chaque session (RGPD).

| Colonne | Type SQL | Clé / Contrainte | Description |
|---|---|---|---|
| `id_fait` | `INT` | `PK, AUTO_INCREMENT` | Identifiant unique du fait |
| `id_session` | `VARCHAR(32)` | `NOT NULL, INDEX (idx_fact_session)` | Identifiant de session anonyme (cookie, toujours présent) |
| `id_utilisateur` | `VARCHAR(50)` | `NULL` | Identifiant utilisateur si connecté, sinon `NULL` |
| `code_insee` | `VARCHAR(5)` | `NOT NULL, FK -> Dim_Commune(code_insee)` | Code INSEE de la commune |
| `id_culture` | `INT` | `NOT NULL, FK -> Dim_Culture(id_culture)` | Identifiant entier de la culture |
| `id_modele` | `INT` | `NOT NULL, FK -> Dim_Modele(id_modele)` | Identifiant entier du modèle climatique |
| `id_temps` | `INT` | `NOT NULL, FK -> Dim_Temps(id_temps)` | Identifiant de l'horizon temporel (`Dim_Temps`) |
| `indicateur` | `VARCHAR(50)` | `NOT NULL` | Nom de l'indicateur calculé |
| `valeur` | `DOUBLE` | `NULL` | Moyenne annuelle calculée (`NULL` pour `viabilite`) |
| `unite` | `VARCHAR(20)` | `NULL` | Unité de mesure |
| `verdict` | `VARCHAR(20)` | `NULL` | `"viable"`, `"a_risque"`, `"non_viable"` ou `NULL` |
| `nb_annees` | `INT` | `NOT NULL` | Nombre d'années prises en compte |
| `nb_jours_ignores` | `INT` | `NOT NULL` | Nombre de jours écartés (`null`) |
| `date_calcul` | `DATETIME` | `NOT NULL DEFAULT CURRENT_TIMESTAMP` | Horodatage du calcul (traçabilité / purge RGPD) |

### Enregistrement (Transaction `DELETE` puis `INSERT`)
Après calcul par DATA, l'enregistrement remplace la ligne existante **de la même session** pour la combinaison métier `(id_session, code_insee, id_culture, id_modele, id_temps, indicateur)` au sein d'une transaction afin d'éviter les doublons et de garantir l'atomicité (`ROLLBACK` en cas d'erreur) :

```sql
START TRANSACTION;

DELETE FROM Fact_Indicateur
WHERE id_session = :id_session
  AND code_insee = :code_insee
  AND id_culture = :id_culture
  AND id_modele  = :id_modele
  AND id_temps   = :id_temps
  AND indicateur = :indicateur;

INSERT INTO Fact_Indicateur (
    id_session, id_utilisateur, code_insee, id_culture, id_modele,
    id_temps, indicateur, valeur, unite, verdict,
    nb_annees, nb_jours_ignores, date_calcul
) VALUES (
    :id_session, :id_utilisateur, :code_insee, :id_culture, :id_modele,
    :id_temps, :indicateur, :valeur, :unite, :verdict,
    :nb_annees, :nb_jours_ignores, NOW()
);

COMMIT;
```

### Ordre de déploiement du changement de clé (décision 9)

Deux changements vont ensemble : le script SQL (`id_session` dans la clé d'unicité et `id_session NOT NULL`) et le `DELETE` de `models/db.py` (il doit contenir `WHERE id_session = :id_session`).

**L'ordre à respecter :**

1. DATA lance `sql/migration_sigma_et_cle_session.sql` sur la base partagée (étape par étape, consignes dans le fichier) et **prévient DEV dès que c'est fait**.
2. Ensuite seulement, le code avec le nouveau `DELETE` est fusionné dans `main` et déployé.

**Pourquoi cet ordre :** une fois la migration faite, l'ancien code continue de marcher (son `DELETE` efface toujours les lignes de la combinaison, et la nouvelle clé accepte l'`INSERT`). À l'inverse, si le nouveau code passait avant la migration, l'ancienne clé (sans `id_session`) refuserait l'`INSERT` d'un deuxième visiteur sur la même combinaison, et l'enregistrement casserait.

**Qui écrit le changement dans `models/db.py` :** DATA l'a déjà écrit et testé, avec la nouvelle fonction `enregistrer_reference_bilan` : deux petites lignes à changer dans le `DELETE` de `enregistrer_fact_indicateur` (le `WHERE` et le paramètre `id_session`). DEV **ne le modifie pas en parallèle** (sinon conflit à la fusion) : il relit et valide dans la Pull Request de DATA. Si DEV préfère l'écrire lui-même, il le dit avant l'ouverture de la Pull Request et DATA retire cette partie.

La migration est écrite et vérifiée sur SQLite, **pas encore lancée sur MySQL (AlwaysData)**. Elle est donc « prête à lancer », pas « déjà appliquée ».

### Table de référence du bilan hydrique (`Ref_Bilan_Hydrique`)
Une ligne par commune et par modèle, remplie à l'avance (et non à chaque demande, pour éviter de recharger 30 ans de météo et les erreurs « 429 » de l'API) :

| Colonne | Type SQL | Clé / Contrainte | Description |
|---|---|---|---|
| `code_insee` | `VARCHAR(5)` | `PK, FK -> Dim_Commune(code_insee)` | Commune |
| `id_modele` | `INT` | `PK, FK -> Dim_Modele(id_modele)` | Modèle climatique |
| `bilan_moyen_mm` | `DOUBLE` | `NOT NULL` | Bilan hydrique moyen `1991-2020` (moyenne des bilans annuels, fenêtre avril-octobre) |
| `ecart_type_mm` | `DOUBLE` | `NOT NULL` | Écart-type d'échantillon de ces bilans annuels |
| `nb_annees` | `INT` | `NOT NULL` | Nombre d'années exploitables |
| `date_calcul` | `DATETIME` | `NOT NULL DEFAULT CURRENT_TIMESTAMP` | Horodatage |

La base déjà en ligne se met à jour avec `sql/migration_sigma_et_cle_session.sql` (sans perte de données) ; `Script_v3.sql` recrée tout.

## Partie F — Jeu de tests de référence (résultats attendus calculés à la main)

Tous les tests ci-dessous utilisent la commune `51454` (Reims, latitude `49.2583`), le modèle `MRI_AGCM3_2_S`, l'horizon `"2050"` (sauf mention contraire) et un `id_session` valide non vide. Les seuils utilisés sont ceux de `Dim_Culture`. Pour le verdict du `bilan_hydrique`, la référence de test de Reims et du modèle `MRI_AGCM3_2_S` est `bilan_moyen_mm = -300`, `ecart_type_mm = 40` (donc `0.75 σ = 30 mm` et `1.5 σ = 60 mm`).

### Test 1 — Jours de gel et journée exactement au seuil (`vigne`, `seuil_gel_c = -2.0`)
Règle appliquée : `t_min < -2.0` (strictement).

| `date` | `t_min` (°C) | Compté comme gel ? | Justification |
|---|---|---|---|
| `2050-04-10` | `-5.0` | Oui (`1`) | `-5.0 < -2.0` |
| `2050-04-11` | `-1.0` | Non (`0`) | `-1.0 >= -2.0` |
| `2050-04-12` | `-3.2` | Oui (`1`) | `-3.2 < -2.0` |
| `2050-04-13` | `0.4` | Non (`0`) | `0.4 >= -2.0` |
| `2050-04-14` | `-2.0` | Non (`0`) | `-2.0 == -2.0` (cas limite au seuil exact : strictement `<`, donc exclu) |

**Résultat attendu :** `valeur = 2.0` (`-5.0` et `-3.2`), `nb_annees = 1`, `nb_jours_ignores = 0`, `verdict = "a_risque"`.

---

### Tableau complet des cas nominaux et cas limites

| # | Cas testé | Paramètres & Entrée | Résultat attendu (calculé à la main) |
|---|---|---|---|
| **2** | **GDD avec plafond** (`mais_grain`, `t_base_c = 6`, `plafond_gdd_c = 30`) | `2050-07-01` : `t_min = 14`, `t_max = 38` ; `2050-07-02` : `t_min = 2`, `t_max = 8` | `valeur = 16.0` °C·j (J1 : `(14+30)/2 - 6 = 16` ; J2 : `(2+8)/2 - 6 = -1` ramené à `0`), `nb_annees = 1`, `nb_jours_ignores = 0` |
| **3** | **Stress thermique & seuil exact** (`mais_grain`, `seuil_stress_thermique_c = 35.0`) | `t_max` : `38.0`, `35.0`, `36.1` | `valeur = 2.0` jours (`35.0` pile est exclu car `>` strict), `verdict = "viable"` |
| **4** | **Valeur manquante (`null`)** (`vigne`, `seuil_gel_c = -2.0`) | 4 jours en avril : `-5.0`, `null`, `-3.2`, `0.4` | `nb_jours_ignores = 1`, `valeur = 2.0`, `verdict = "a_risque"` |
| **5** | **Culture inconnue** | `id_culture = "riz"` | Erreur `CULTURE_INCONNUE` |
| **6** | **Trop de valeurs manquantes (> 50 %)** | 3 jours dans la fenêtre dont 2 avec `t_min = null` | Erreur `DONNEES_INSUFFISANTES` |
| **7** | **Bilan hydrique d'un jour** (`vigne`) | `2050-06-21` : `t_min = 12`, `t_max = 25`, `precip = 0` | `valeur = -5.13` mm (ET0 ≈ `5.13` mm/jour, tolérance `± 0.05`) |
| **8** | **Série hors période** | 1 seule ligne datée du `2020-04-10` avec `horizon = "2050"` | Erreur `SERIE_VIDE` |
| **9** | **Identité manquante** | `id_session = ""` | Erreur `IDENTITE_MANQUANTE` |
| **10** | **Viabilité (pire verdict)** (`vigne`) | `2050-04-10` (`t_min = -5`, `t_max = 12`, `precip = 2`) ; `2050-07-10` (`t_min = 15`, `t_max = 37`, `precip = 0`) | `jours_gel` (`a_risque`), `gdd` (`non_viable`), `stress_thermique` (`viable`), `bilan_hydrique` (`viable` : bilan d'environ -8 mm, bien au-dessus de la référence de -300 mm) → `viabilite` : `verdict = "non_viable"`, `valeur = null`, `facteur_limitant = ["gdd"]` |
| **11** | **Cas limite : Année sans aucun gel** (`vigne`, `seuil_gel_c = -2.0`) | `2050-04-10` : `t_min = 2.5` ; `2050-04-11` : `t_min = 4.0` ; `2050-05-01` : `t_min = 8.2` | `valeur = 0.0` jour, `nb_annees = 1`, `nb_jours_ignores = 0`, `verdict = "viable"` |
| **12** | **Cas limite : Canicule prolongée** (`mais_grain`, `seuil_stress_thermique_c = 35.0`) | 6 jours consécutifs en juillet 2050 avec `t_max = 38.0` °C | `valeur = 6.0` jours, `nb_annees = 1`, `nb_jours_ignores = 0`, `verdict = "a_risque"` (`5 < 6 <= 15`) |
| **13** | **Cas limite : Série multi-annuelle (moyenne sur 2 ans)** (`vigne`, `seuil_gel_c = -2.0`) | Année 2049 : 2 jours à `-4.0` °C (total 2049 = `2`) ; Année 2050 : 4 jours à `-3.5` °C (total 2050 = `4`) | `valeur = 3.0` jours (`(2 + 4) / 2`), `nb_annees = 2`, `nb_jours_ignores = 0`, `verdict = "a_risque"` |
| **14** | **Bilan hydrique : frontières du verdict** (horizon `"2050"`, référence `-300` mm, `σ = 40`) | `valeur` du bilan : `-300.00`, `-329.99`, `-330.00`, `-360.00`, `-360.01` | aggravation `0`, `29.99`, `30`, `60`, `60.01` mm → `viable`, `viable`, `a_risque` (pile `0.75 σ`), `a_risque` (pile `1.5 σ`), `non_viable` |
| **15** | **Bilan hydrique : cas relevé par le prof** (`mais_grain`, Toulouse) | bilan de `-299` mm en `reference` et en `2050` (`σ = 60`) | aggravation `0` → `viable` (l'ancienne règle donnait `non_viable` : `299 / 495 = 60 % > 50 %`). Avec `-399` mm en `2050` : aggravation `100 mm = 1.67 σ` → `non_viable` |
| **16** | **Bilan hydrique : horizon `"reference"`** | n'importe quelle série, aucune ligne dans `Ref_Bilan_Hydrique` | `verdict = "viable"`, la table n'est pas lue |
| **17** | **Bilan hydrique : référence absente ou inutilisable** (horizon `"2050"`) | pas de ligne pour la commune et le modèle ; ou `ecart_type_mm = 0` | `verdict = null` (pas d'erreur) ; `viabilite` ignore ce verdict |
| **18** | **Bilan hydrique : indépendant de la culture** | même série et même référence pour `vigne`, `mais_grain`, `olivier` | même verdict pour les trois (bilan `-345` mm : aggravation `45 mm` → `a_risque`) |
| **19** | **`facteur_limitant` : plusieurs responsables** (`vigne`) | `jours_gel` et `bilan_hydrique` sont `non_viable`, `gdd` et `stress_thermique` sont `viable` | `viabilite` : `verdict = "non_viable"`, `facteur_limitant = ["jours_gel", "bilan_hydrique"]` (dans cet ordre) ; les 4 autres indicateurs ont `facteur_limitant = null` |
| **20** | **`facteur_limitant` : tout est `viable`** | les 4 indicateurs sont `viable` (ou `null`) | `viabilite` : `verdict = "viable"`, `facteur_limitant = null` |
| **21** | **Fourchette : les 2 modèles sont d'accord** (`vigne`, `jours_gel`) | MRI et CMCC donnent `2.0` jours chacun | `min = 2.0`, `max = 2.0`, `verdict = "a_risque"`, `accord = true` |
| **22** | **Fourchette : désaccord** (`vigne`, `jours_gel`) | MRI donne `2.0` jours (`a_risque`), CMCC donne `0.0` jour (`viable`) | `min = 0.0`, `max = 2.0`, `verdict = "a_risque"` (le plus défavorable), `accord = false`, `par_modele` contient les 2 résultats |
| **23** | **Fourchette : un verdict `null`** (`bilan_hydrique`) | pas de ligne `Ref_Bilan_Hydrique` pour CMCC, MRI est `non_viable` | `verdict = "non_viable"`, `accord = false` |
| **24** | **Fourchette : `viabilite`** | MRI `non_viable` (`["gdd"]`), CMCC `a_risque` (`["jours_gel", "bilan_hydrique"]`) | `min = null`, `max = null`, `verdict = "non_viable"`, `facteur_limitant = ["gdd"]`, `accord = false` |
| **25** | **Fourchette : modèles invalides** | `series_par_modele` ne contient que `MRI_AGCM3_2_S` | erreur `MODELES_INVALIDES`, rien n'est enregistré |
| **26** | **Fourchette : un modèle en erreur sur un indicateur** | la série CMCC a plus de 50 % de `null` dans la fenêtre | pour chaque indicateur concerné : erreur `DONNEES_INSUFFISANTES` (le message cite `CMCC_CM2_VHR4`), rien n'est enregistré pour cet indicateur ni pour MRI ; les indicateurs non concernés sont calculés et enregistrés normalement |
| **27** | **Fourchette : enregistrement** | appel normal sur les 2 modèles | `Fact_Indicateur` reçoit une ligne par modèle et par indicateur (2 × 5 = 10 lignes), avec 2 `id_modele` différents et le même `id_session` |
| **28** | **`jours_gel` : frontières du verdict** (`vigne`) | `valeur` : `0.0`, `0.9`, `1.0`, `3.0`, `3.1` jours | `viable`, `viable`, `a_risque` (pile `1`), `a_risque` (pile `3`), `non_viable` |
| **29** | **`jours_gel` : un seul jour de gel en 10 ans** (`vigne`, `seuil_gel_c = -2.0`) | 10 années de jours valides sans gel, sauf un seul jour avec `t_min = -3.0` dans toute la période | `valeur = 0.1` jour, `nb_annees = 10`, `verdict = "viable"` (l'ancienne règle donnait `a_risque`) |
| **30** | **Repli : un seul modèle disponible** (test côté DEV) | l'appel API de CMCC échoue, celui de MRI réussit | DEV appelle `calculer_et_enregistrer` avec la série MRI et `modele = "MRI_AGCM3_2_S"` : 5 résultats au format de la partie B, 5 lignes enregistrées (un seul `id_modele`), mention « un seul modèle disponible », ni `min`, ni `max`, ni `accord` |

---

## Les décisions actées ensemble (DEV + DATA)

| # | Question | Décision retenue | Justification | Validé |
|---|---|---|---|---|
| 1 | Format d'échange : JSON ou CSV ? | **JSON** | L'API Open-Meteo répond en JSON ; évite une double conversion. | ☑ |
| 2 | Qui écrit dans `Fact_Indicateur` ? | **DATA calcule et déclenche l'enregistrement ; DEV fournit la fonction d'écriture** | DATA fournit `calculer_et_enregistrer` (partie C) ; DEV fournit `enregistrer_fact_indicateur` (`models/db.py`) et l'appelle depuis le contrôleur par une seule ligne. | ☑ |
| 3 | Que veut dire « horizon » ? | **10 années finissant à l'horizon**, `"reference"` = `1991-2020` | L'API s'arrête en 2050 ; `1991-2020` correspond à la normale OMM. | ☑ |
| 4 | La fonction lit-elle seuils et latitude elle-même ? | **Oui**, dans `Dim_Culture` et `Dim_Commune` via `.env` | Garantit la source unique de vérité en base AlwaysData. | ☑ |
| 5 | Quelle fenêtre pour le MVP ? | **1er avril → 31 octobre pour toutes les cultures** | Couvre la saison de croissance et les gelées tardives/précoces. | ☑ |
| 6 | Quelles règles de verdict ? | **Seuils de la partie C** | Règle déterministe validée par DATA pour le MVP. | ☑ |
| 7 | Codes d'erreur et règle des 50 % ? | **Liste de la partie D** | Permet une gestion propre des séries incomplètes ou invalides. | ☑ |
| 8 | Ajouter `plafond_gdd_c` (`Dim_Culture`) et `latitude` (`Dim_Commune`) ? | **Oui** | Indispensables pour le calcul du GDD plafonné (maïs) et de l'ET0 (Hargreaves). | ☑ |
| 9 | Que contient la clé d'unicité de `Fact_Indicateur` ? | **`(id_session, code_insee, id_culture, id_modele, id_temps, indicateur)`** | Isolation par session et effacement RGPD ciblé (`WHERE id_session = ...`) sans écraser les calculs d'un autre visiteur. Impact `models/db.py` : ajouter `id_session` dans la contrainte `UNIQUE` et dans le `DELETE` avant `INSERT`. | ☑ DEV (10/12) · ☐ ordre de déploiement à caler (partie E) |
| 10 | Comment juge-t-on le verdict du `bilan_hydrique` ? | **Aggravation par rapport à la référence `1991-2020`, en écarts-types (σ) du bilan annuel : `viable` sous `0.75 σ`, `a_risque` jusqu'à `1.5 σ`, `non_viable` au-delà** | L'ancienne règle (déficit comparé à `besoin_eau_mm`) classait le maïs à Toulouse `non_viable` dès la référence (`-299` mm) : le verdict ne mesurait pas l'effet du climat futur (retour du jalon 3). Seuils choisis par l'équipe, sans source externe. Impact : table `Ref_Bilan_Hydrique`, `dims.lire_reference_bilan`, `scripts/precalculer_references.py`. | ☑ DATA (10/12) · ☑ DEV sur le principe (10/12) · ☐ cas du gel à régler (décision 15) |
| 11 | Quels modèles climatiques utilise-t-on pour la fourchette (incertitude) ? | **2 modèles : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`** (les 5 autres de `Dim_Modele` ne sont pas utilisés) | DEV doit connaître les noms exacts pour faire un appel par modèle et ne pas enregistrer une série sous le mauvais modèle. Impact : 2 appels par combinaison, une ligne de `Ref_Bilan_Hydrique` par commune et par modèle. | ☑ DATA (10/12) · ☑ DEV (10/12) · ☐ données des 2 modèles à vérifier (10 communes) |
| 12 | Quel format pour `facteur_limitant` ? | **Une liste de textes** (`["gdd", "bilan_hydrique"]`), même pour un seul responsable ; `null` s'il n'y en a pas ; le champ est toujours présent (14 champs), `null` pour les 4 indicateurs autres que `viabilite` | Proposition de DEV (10/12). Un type unique (liste ou `null`) évite à DEV de traiter tantôt un texte, tantôt une liste. Non stocké dans `Fact_Indicateur`. | ☑ DEV (10/12) · ☐ à confirmer DATA |
| 13 | Comment obtient-on et affiche-t-on la fourchette entre 2 modèles ? | **Fonction `calculer_fourchette(series_par_modele, code_culture, horizon, id_session, id_utilisateur=None)`** ; résultat `min` / `max` / `verdict` (le plus défavorable) / `accord` / `par_modele` ; en cas de désaccord on affiche le verdict le plus défavorable avec la mention « les modèles ne sont pas d'accord » | Répond aux 4 questions de DEV (fonction et paramètres, exemple de résultat, 2 modèles fermes, verdict en cas de désaccord). Impact code : nouvelle fonction dans `data/chaine.py`, nouveau code d'erreur `MODELES_INVALIDES`, 2 appels à l'API côté DEV. | ☑ DEV (10/12) · ☐ à confirmer DATA |
| 14 | Que fait DEV si l'API échoue pour un seul des 2 modèles ? | **Il affiche un seul modèle** avec `calculer_et_enregistrer` (fonction à un seul modèle) et la mention « un seul modèle disponible » ; pas de fourchette. Si les 2 échouent : « données indisponibles ». | Proposition de DEV (10/12) : l'utilisateur voit un résultat plutôt qu'une erreur, et l'absence de fourchette est dite clairement. Voir partie C, « Si un des 2 appels à l'API échoue ». | ☑ DEV (10/12) · ☐ à confirmer DATA |
| 15 | Quand le `jours_gel` est-il `viable` ? | **`valeur < 1` jour par an en moyenne** (au lieu de `valeur == 0`) ; `a_risque` de `1` à `3` jours inclus ; `non_viable` au-delà de `3`. *Proposition de DATA.* | Avec `valeur == 0`, un seul jour de gel en 10 ans (`0.1` jour par an) donnait `a_risque` : cas relevé par DEV, qui indique que le prof l'a aussi cité pour le maïs à Toulouse. Le seuil de `1` jour par an est un choix de l'équipe, sans source externe. | ☐ à valider (DATA et DEV) |

---

## Limites connues du MVP

- **Le blé tendre d'hiver** a un cycle à cheval sur deux années civiles (semis en octobre, récolte en juillet) : la fenêtre `1er avril → 31 octobre` ne couvre qu'une partie de son cycle. Le MVP s'appuie en priorité sur la **vigne** et le **maïs grain**.
- **`jours_gel`** mesure un nombre cumulé de jours sous le seuil sur la fenêtre, sans pondération par stade phénologique (débourrement, floraison), qui pourra être affinée en Sprint 2.
- **`bilan_hydrique`** : l'ET0 de Hargreaves est celle d'une surface de référence, pas la consommation d'une culture donnée (pas de coefficient cultural Kc) : le déficit en mm n'est donc pas un besoin d'irrigation réel, et le verdict juge seulement son **évolution**. Un gros déficit stable est `viable` ; le déficit en mm reste affiché pour que cela se voie.
- **Seuils du verdict du `bilan_hydrique`** (`0.75 σ` et `1.5 σ`) : choix de l'équipe, sans source externe. Avec seulement 2 modèles et 10 années par horizon, les écarts observés restent proches de la variation naturelle d'une année à l'autre ; la comparaison des 2 modèles (incertitude) sert à le vérifier.
- **`facteur_limitant`** n'est pas stocké en base : il est recalculé à chaque appel. Si DEV veut l'historiser, il faudra une colonne dans `Fact_Indicateur` (donc un nouveau script SQL).
- **Fenêtre commune à toutes les cultures** (1er avril → 31 octobre) : elle peut compter des gelées d'avril qui n'atteignent pas une culture pas encore semée (ex. le maïs). La tolérance de `1` jour par an (décision 15) atténue le problème sans le résoudre ; la fenêtre par culture (plan J4.1) reste à faire.
- **Deux modèles = une fourchette minimale**, pas une probabilité : 2 valeurs donnent un écart, pas une marge d'erreur statistique.
- **Référence précalculée** : il faut une ligne de `Ref_Bilan_Hydrique` par commune **et par modèle** utilisé ; sans elle, le verdict du bilan est `null`. Après chaque `Script_v3.sql`, relancer `python -m scripts.precalculer_references MRI_AGCM3_2_S CMCC_CM2_VHR4` (sans argument, le script ne fait que `MRI_AGCM3_2_S`).

