# Ligne d'appel DATA pour DEV

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · version 2 du 15/12/2026 · auteure : pôle DATA

Cette page donne à DEV **la ligne exacte** qui relie la série climatique, le calcul des indicateurs et l'enregistrement en base.

## Où la mettre

Dans `controllers/carte.py`, à l'endroit marqué « Étape 9 » : quand `selection_valide` est vrai.

## Le code

```python
from flask import current_app
from models.client_api import obtenir_serie, ClientAPIErreur
from models.identite import obtenir_id_session
from data.chaine import calculer_et_enregistrer

if selection_valide:
    try:
        serie = obtenir_serie(choix["code_insee"], MODELE, choix["horizon"])
        resultats = calculer_et_enregistrer(
            serie, choix["culture"], choix["horizon"], MODELE, obtenir_id_session())
    except ClientAPIErreur as e:
        erreur = e.message                       # message prévu pour l'utilisateur
    except Exception:
        current_app.logger.exception("calcul ou enregistrement impossible")   # le détail reste dans les journaux
        erreur = "Le service est momentanément indisponible. Veuillez réessayer plus tard."
```

La ligne utile est `calculer_et_enregistrer(serie, culture, horizon, modèle, id_session)`. Elle calcule les cinq indicateurs
(`jours_gel`, `gdd`, `stress_thermique`, `bilan_hydrique`, `viabilite`) puis enregistre chaque résultat valide dans
`Fact_Indicateur` avec `enregistrer_fact_indicateur`.

## Avec les 2 modèles climatiques (fourchette)

Les 2 modèles sont fixés par le contrat (décision 11) : `MRI_AGCM3_2_S` et `CMCC_CM2_VHR4`. Il faut **2 appels à l'API** (un par
modèle), puis **une seule ligne** :

```python
from data.chaine import calculer_fourchette

serie_mri = obtenir_serie(choix["code_insee"], "MRI_AGCM3_2_S", choix["horizon"])
serie_cmcc = obtenir_serie(choix["code_insee"], "CMCC_CM2_VHR4", choix["horizon"])
resultats = calculer_fourchette({"MRI_AGCM3_2_S": serie_mri, "CMCC_CM2_VHR4": serie_cmcc},
                                choix["culture"], choix["horizon"], obtenir_id_session())
```

`resultats` est `{indicateur: résultat}`. Chaque résultat contient `indicateur`, `unite`, `min`, `max`, `verdict` (le plus défavorable
des 2 modèles), `accord` (`False` si les 2 verdicts diffèrent : afficher « les modèles ne sont pas d'accord »), `facteur_limitant`
et `par_modele` (le résultat complet de chaque modèle, format de la partie B). Pour `viabilite`, `min` et `max` valent `None`.

Chaque série doit venir du modèle qui porte son nom : la fonction ne peut pas le vérifier. Si `series_par_modele` n'a pas
exactement ces 2 clés, la fonction renvoie `{"erreur": "MODELES_INVALIDES", ...}`.

**Si l'API échoue pour un seul des 2 modèles** (décision 14) : ne pas appeler `calculer_fourchette`. Appeler
`calculer_et_enregistrer` avec la série du modèle qui a répondu et son nom, afficher ses résultats sans fourchette, avec la mention
« un seul modèle disponible ». Si les 2 échouent : « données indisponibles ».

## Ce que `resultats` contient

Un dictionnaire `{indicateur: résultat}`. Un résultat est au format du contrat (partie B) ; par exemple, pour `jours_gel` :

```python
{"id_session": "…", "id_utilisateur": None, "code_insee": "51454", "id_culture": "vigne",
 "horizon": "2050", "modele": "MRI_AGCM3_2_S", "periode": "2041-2050", "indicateur": "jours_gel",
 "valeur": 0.0, "unite": "jours", "verdict": "viable", "facteur_limitant": None,
 "nb_annees": 1, "nb_jours_ignores": 0}
```

À afficher : `valeur` avec son `unite`, et le `verdict` (`viable`, `a_risque` ou `non_viable`). Pour `viabilite`, `valeur`
est vide : on n'affiche que le verdict, qui est le pire des quatre autres, et `facteur_limitant` : la **liste** des indicateurs
responsables de ce verdict (ex. `["gdd", "bilan_hydrique"]`), ou `None` si tout est viable. Pour les quatre autres
indicateurs, `facteur_limitant` vaut toujours `None`.

**Un résultat qui contient la clé `erreur`** (par exemple `SERIE_VIDE` ou `CULTURE_INCONNUE`) n'est pas enregistré. On affiche
son `message` et on n'affiche aucune valeur.

## Ce qu'il faut avoir avant

1. Dans `main` : le dossier `data/` (branche `sql-data`), `models/db.py` avec `enregistrer_fact_indicateur` (branche `sql-data`)
   et `models/identite.py` (branche `feature/tache-c-identite-session`). Les trois branches se fusionnent sans conflit (essai du 01/12).
2. Un fichier `.env` sur le serveur, avec `DB_HOST`, `DB_NAME` (vraie base : `sae_301`), `DB_USER` et `DB_PASSWORD`.
3. `PyMySQL` installé (il est déjà dans `requirements.txt`).

## Ce qui est vérifié

- `python data/test_chaine.py` : 26 tests sur les valeurs envoyées en base (résultats calculés à la main), dont la fourchette entre les 2 modèles.
- La chaîne a été essayée avec la vraie fonction `enregistrer_fact_indicateur` sur une copie de la structure de `Fact_Indicateur` :
  5 lignes écrites, et un second appel avec les mêmes choix remplace les lignes au lieu d'en ajouter.
- Les tests du calcul : `python data/test_calcul_indicateurs.py` (66 tests) et `python data/test_seuils_base.py` (6 tests sur la vraie base).

## À savoir

- La clé métier de `Fact_Indicateur` est (**session**, commune, culture, modèle, horizon, indicateur) : deux visiteurs qui choisissent
  la même combinaison gardent chacun leur ligne ; un même visiteur qui refait le même choix remplace sa propre ligne.
- L'échantillon `echantillons/serie_51454_MRI_AGCM3_2_S.json` ne couvre que 7 jours d'avril 2049. Il sert aux tests, pas à une démonstration :
  avec lui, `gdd` vaut 0 et `viabilite` sort `non_viable`. Pour une démonstration, il faut la série de la saison complète.
- Deux couples ont une période de comptage propre (décision 16) : la chaleur du **blé tendre** (1er mai → 31 juillet) et le
  gel de l'**olivier** (1er novembre → 31 mars). Il faut donc fournir **l'année entière** (janvier à décembre), comme le fait
  déjà l'API pour chaque horizon. Pour l'olivier, une série limitée à avril-octobre donne `SERIE_VIDE` (le gel d'hiver n'y est pas).
