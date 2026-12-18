# Courbes d'évolution : partie DATA

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · semaine 50 (J4.2) · auteure : Jade (pôle DATA) · à valider avec DEV et Amir

## À quoi ça sert

Une courbe montre **comment un indicateur change** entre le passé et 2050, pour une commune et une culture :
`reference` (1991-2020), puis 2030, 2040 et 2050. Pour chaque point, on garde la valeur des **2 modèles climatiques**
du contrat. L'écart entre les deux (la **fourchette**, `min` à `max`) sert à dessiner l'incertitude : une bande
autour de la courbe.

Ce module ne calcule rien : il **lit** ce qui est déjà dans `Fact_Indicateur` (`data/courbes.py`).

## Comment l'appeler

```python
from data.acces_base import connecter
from data.courbes import preparer_courbe, preparer_courbes

connexion = connecter()
try:
    courbe = preparer_courbe(connexion, "51454", "vigne", "gdd")     # un indicateur
    toutes = preparer_courbes(connexion, "51454", "vigne")           # les 4 indicateurs : {indicateur: courbe}
finally:
    connexion.close()
# jsonify(courbe) est prêt à partir vers le navigateur
```

- Indicateurs acceptés : `jours_gel`, `gdd`, `stress_thermique`, `bilan_hydrique`. Pour `viabilite` (pas de valeur
  chiffrée), la fonction lève `ValueError` : à attraper dans la route (réponse 400).
- Par défaut, les valeurs viennent de la session technique `precalcul-carte` (celle du précalcul de la carte) : la
  courbe est donc complète quoi que le visiteur ait déjà demandé. `id_session="..."` lit la session d'un visiteur.
- Aucun identifiant de session ni d'utilisateur ne sort dans le résultat.

## Ce que reçoit DEV

Exemple réel (Reims, vigne, `gdd`), raccourci à 2 points sur 4 :

```json
{
  "code_insee": "51454", "nom_commune": "Reims", "code_culture": "vigne", "nom_culture": "Vigne",
  "indicateur": "gdd", "unite": "°C·j", "calcule": true,
  "modeles": ["MRI_AGCM3_2_S", "CMCC_CM2_VHR4"],
  "points": [
    {"horizon": "reference", "periode": "1991-2020", "annee_debut": 1991, "annee_fin": 2020,
     "min": 1100.0, "max": 1150.0, "verdict": "non_viable", "accord": true,
     "nb_modeles": 2, "modeles_manquants": [],
     "par_modele": {"MRI_AGCM3_2_S": {"valeur": 1100.0, "verdict": "non_viable", "nb_annees": 10, "nb_jours_ignores": 0},
                    "CMCC_CM2_VHR4": {"valeur": 1150.0, "verdict": "non_viable", "nb_annees": 10, "nb_jours_ignores": 0}}},
    {"horizon": "2050", "periode": "2041-2050", "annee_debut": 2041, "annee_fin": 2050,
     "min": 1400.0, "max": 1500.0, "verdict": "viable", "accord": true,
     "nb_modeles": 2, "modeles_manquants": [], "par_modele": {"…": "comme ci-dessus"}}
  ],
  "horizons_manquants": [],
  "complet": true
}
```

Pour tracer : l'axe horizontal = `periode` (ou `annee_debut`) ; la bande = de `min` à `max` ; la couleur du point =
`verdict` ; une ligne par modèle = `par_modele[nom]["valeur"]`. Les noms des champs `min`, `max`, `verdict`, `accord` et
`par_modele` sont les mêmes que ceux de la fourchette du contrat (`calculer_fourchette`).

## Règles de lecture

| Champ | Règle |
|---|---|
| `min`, `max` | plus petite et plus grande valeur des modèles qui ont une valeur ; avec un seul modèle, `min = max` |
| `verdict` | le **pire** des verdicts des modèles (principe de précaution) |
| `accord` | `true` ou `false` si les 2 modèles sont là ; `null` s'il n'y en a qu'un (rien à comparer) |
| `horizons_manquants` | les horizons sans résultat : ils n'apparaissent pas dans `points`, on ne les devine jamais |
| `complet` | `true` seulement si les 4 horizons sont là **avec les 2 modèles** ; sinon, afficher « données incomplètes » |
| `calcule` | `false` si rien n'est en base pour cette commune et cette culture : `points` est alors vide |

Seuls les 2 modèles du contrat (`MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`) comptent : un autre modèle présent en base est ignoré.

## Pour que les courbes soient complètes

Le précalcul de la carte (`scripts/precalculer_carte.py`, d'Arthy) ne calcule par défaut que `reference` et `2050`, avec
un seul modèle. Pour des courbes complètes :

```bash
python -m scripts.precalculer_carte --horizons reference 2030 2040 2050 --modeles MRI_AGCM3_2_S CMCC_CM2_VHR4
```

Ça fait beaucoup d'appels à l'API (80 séries pour 10 communes) : prévoir de le lancer en plusieurs fois si l'API répond « 429 ».
Les séries déjà reçues sont gardées en cache pendant 24 h.

## Tests

`python data/test_courbes.py` (21 tests, base SQLite en mémoire, valeurs écrites à la main).
