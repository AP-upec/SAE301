# Données de carte : format pour DEV

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · S50 (J4.2) · auteure : Arthy (pôle DATA) · brouillon à valider avec DEV

## La fonction

```python
from data.acces_base import connecter, DimsBase
from data.donnees_carte import preparer_donnees_carte

connexion = connecter()
try:
    points = preparer_donnees_carte(DimsBase(connexion), "vigne", "2050")                 # tous les modèles
    # points = preparer_donnees_carte(DimsBase(connexion), "vigne", "2050", "MRI_AGCM3_2_S")  # un seul modèle
finally:
    connexion.close()
return jsonify(points)
```

`culture` = `code_culture` (`vigne`, `mais_grain`…), `horizon` = `reference`, `2030`, `2040` ou `2050`.
La fonction **lit** `Fact_Indicateur`, elle ne calcule rien. Une commune qui n'a pas de résultat est renvoyée quand même,
avec `calcule: false` : à afficher en gris, « non calculée ».

## Un point (une commune)

```json
{
  "code_insee": "51454", "nom_commune": "Reims", "latitude": 49.2583, "longitude": 4.0317,
  "code_culture": "vigne", "nom_culture": "Vigne", "horizon": "2050", "periode": "2041-2050",
  "calcule": true,
  "modeles": ["HiRAM_SIT_HR", "MRI_AGCM3_2_S"], "nb_modeles": 2,
  "verdict": "non_viable",
  "verdict_min": "viable",
  "accord_modeles": false,
  "verdicts_par_modele": {"HiRAM_SIT_HR": "non_viable", "MRI_AGCM3_2_S": "viable"},
  "facteurs_limitants": ["jours_gel"],
  "indicateurs": {
    "jours_gel": {
      "unite": "jours", "valeur_min": 0.0, "valeur_max": 8.0, "valeur_moy": 4.0, "verdict": "non_viable",
      "par_modele": {"MRI_AGCM3_2_S": {"valeur": 0.0, "verdict": "viable", "nb_annees": 10, "nb_jours_ignores": 0},
                     "HiRAM_SIT_HR": {"valeur": 8.0, "verdict": "non_viable", "nb_annees": 10, "nb_jours_ignores": 0}}
    }
  }
}
```

| Champ | Sens |
| --- | --- |
| `verdict` | **Couleur du point.** Pire verdict de `viabilite` parmi les modèles (`viable`, `a_risque`, `non_viable`), `null` si non calculé |
| `verdict_min` | Meilleur verdict parmi les modèles. Si `verdict` ≠ `verdict_min` : les modèles ne sont pas d'accord, à montrer (halo, hachures, mention « incertain ») |
| `accord_modeles` | `true` si tous les modèles donnent le même verdict, `null` si non calculé |
| `facteurs_limitants` | Indicateurs dont le verdict est le pire de la commune (vide si `viable`) : « pourquoi ce verdict ? » |
| `indicateurs.<nom>.valeur_min` / `valeur_max` | **Fourchette** entre modèles (égales avec un seul modèle) ; `valeur_moy` = moyenne des modèles |
| `indicateurs.<nom>.verdict` | Pire verdict de l'indicateur sur les modèles |
| `calcule` | `false` : aucune ligne en base pour cette culture et cet horizon |

Indicateurs possibles : `jours_gel`, `gdd`, `stress_thermique`, `bilan_hydrique` (`viabilite` n'est pas dans
`indicateurs` : c'est le `verdict` du point). Unités : jours, °C·j, mm.

## À savoir

- `code_insee` est toujours du **texte de 5 caractères** (`"05023"`) : ne jamais le convertir en nombre côté JavaScript.
- Aucun identifiant de session ni d'utilisateur n'est renvoyé.
- Les communes sans coordonnées ne sont pas renvoyées (impossible de les placer).
- Les résultats « précalculés » viennent de `scripts/precalculer_carte.py` (identifiant technique `precalcul-carte`).
- Les données sont déjà prêtes pour le S51 : appeler la fonction deux fois (`reference` puis `2050`) et comparer
  `verdict` donne la carte avant/après.

## Carte avant / après (S51)

```python
from data.donnees_carte import preparer_carte_avant_apres, resumer_bascule

points = preparer_carte_avant_apres(DimsBase(connexion), "vigne")                 # reference -> 2050
points = preparer_carte_avant_apres(DimsBase(connexion), "vigne", nom_modele="MRI_AGCM3_2_S")   # un seul modèle
legende = resumer_bascule(points)       # {"degrade": 6, "stable": 3, "ameliore": 0, "incomplet": 1}
```

Un point par commune :

```json
{
  "code_insee": "51454", "nom_commune": "Reims", "latitude": 49.2583, "longitude": 4.0317,
  "code_culture": "vigne", "horizon_avant": "reference", "horizon_apres": "2050",
  "verdict_avant": "viable", "verdict_apres": "non_viable",
  "evolution": "degrade", "bascule": true, "complet": true,
  "modeles_comparables": true, "modeles_avant": ["MRI_AGCM3_2_S"], "modeles_apres": ["MRI_AGCM3_2_S"],
  "accord_modeles_apres": true, "facteurs_limitants_apres": ["bilan_hydrique"],
  "variations": {"bilan_hydrique": {"unite": "mm", "valeur_avant": -90.0, "valeur_apres": -271.3,
                 "difference": -181.3, "verdict_avant": "a_risque", "verdict_apres": "non_viable"}}
}
```

| Champ | Sens |
| --- | --- |
| `evolution` | `stable`, `degrade` (verdict pire en 2050), `ameliore`, ou `null` si l'un des deux verdicts manque |
| `bascule` | `true` si `degrade` : à mettre en évidence sur la carte |
| `complet` | `false` si un des deux horizons n'est pas calculé : afficher en gris |
| `modeles_comparables` | `false` si les modèles ne sont pas les mêmes avant et après : comparaison à signaler ou à éviter |
| `variations.<indicateur>.difference` | valeur après − valeur avant (moyenne des modèles), dans l'unité de l'indicateur |

Verdicts comparés = pire verdict parmi les modèles, des deux côtés. Aucun verdict n'est jamais deviné.
