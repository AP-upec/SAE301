# Plan de continuité — sprint 1

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · version 1 du 01/12/2026

## Périmètre protégé

Si tout le reste échoue, ce chemin doit fonctionner de bout en bout, déployé :

| Élément | Valeur |
|---|---|
| Commune | Reims (code INSEE 51454) |
| Culture | vigne |
| Indicateur | `jours_gel` (le plus simple : pas d'évapotranspiration) |
| Modèle climatique | `MRI_AGCM3_2_S` |
| Horizon | 2050 (période 2041-2050) |

Tout ce qui est hors de ce périmètre (autres communes, cultures, indicateurs, horizons) est un bonus : on ne le défend pas
au détriment du chemin ci-dessus.

## Le chemin, étape par étape

| # | Étape | Responsable | Fichier |
|---|---|---|---|
| 1 | Choisir commune, culture, horizon | DEV | `controllers/carte.py`, `models/referentiels.py` |
| 2 | Récupérer la série climatique (API Open-Meteo, avec cache 24 h) | DEV | `models/client_api.py`, `models/cache.py` |
| 3 | Calculer les indicateurs, seuils lus en base | DATA (membre 2) | `data/calcul_indicateurs.py`, `data/acces_base.py` |
| 4 | Enregistrer le résultat dans `Fact_Indicateur` | DATA (membre 1) | `models/db.py` (`enregistrer_fact_indicateur`) |
| 5 | Afficher le résultat | DEV | `controllers/tableau.py`, `templates/tableau.html` |

Les étapes 3 et 4 s'appellent par une seule ligne : voir `docs/LIGNE-APPEL-DATA.md`.

## Ce qui peut casser, et la réponse

| Si… | On le voit à… | On fait… |
|---|---|---|
| L'API Open-Meteo est lente ou en panne | message « Les données climatiques sont momentanément indisponibles » (le client attend 20 s au plus, avec deux nouvelles tentatives) | Avant la démonstration, lancer une fois Reims / vigne / 2050 pour remplir le cache (valable 24 h). Si la panne survient pendant la démonstration, montrer le message : on n'affiche jamais une valeur inventée. |
| La base AlwaysData refuse la connexion | message « Le service est momentanément indisponible » ; en test, `python data/test_seuils_base.py` finit avec le code 2 (connexion) ou 1 | Vérifier d'abord le `.env` du serveur : `DB_NAME` doit valoir `sae_301`, et l'utilisateur doit avoir les droits sur cette base (erreur 1044 sinon). |
| Le `.env` est absent ou faux sur le serveur | « Variables manquantes (fichier .env ?) » dans les journaux | Recréer le `.env` à partir de `.env.example`, redémarrer l'application. Le `.env` n'est jamais dans Git. |
| Le déploiement échoue ou l'adresse ne répond plus | l'adresse publique ne s'ouvre pas, depuis une autre machine | Démontrer en local (`flask run`) avec le même `.env`. Garder des captures d'écran et une courte vidéo du chemin complet faites **avant** 19 h. |
| Une modification de dernière minute casse l'application | un test de la chaîne échoue : `python data/test_chaine.py` | Gel du code à 19 h : après, seulement des corrections de bug bloquant, à deux personnes. Revenir au dernier commit qui marche plutôt que de réparer en urgence. |
| Une personne est absente (cas du 01/12) | la tâche n'avance pas | Proposition de remplacement, à valider : membre 1 ↔ membre 2 pour la base et le calcul, membre 3 repris par celui ou celle qui est joignable, avec DEV pour le test en ligne. |
| Un mot de passe apparaît dans Git ou dans l'archive déposée | le script `scripts/verifier_archive.py` le signale (dépôt, ou zip avec `--fabriquer` / un nom de fichier `.zip`) | Changer tout de suite le mot de passe dans AlwaysData, mettre à jour le `.env` du serveur et celui de chaque membre, redémarrer le site, puis supprimer la ligne du dépôt. Une archive se fabrique avec `python scripts/verifier_archive.py --fabriquer ../archive.zip`, jamais à la main (voir le README). |

## Avant de dire « c'est prêt »

1. `python data/test_calcul_indicateurs.py`, `python data/test_chaine.py` et `python data/test_seuils_base.py` finissent avec le code 0.
2. Test de bout en bout **en ligne, depuis une autre machine** que celles de l'équipe : choisir Reims / vigne / 2050, lire la valeur de `jours_gel` et la comparer à une valeur recalculée à part, avec un petit script qui n'utilise pas le module de calcul, sur la série gardée dans le dossier `cache/`.
3. L'archive à déposer est fabriquée par `python scripts/verifier_archive.py --fabriquer ../archive.zip` et le script ne signale rien (il contrôle le zip lui-même, pas seulement le dépôt).
4. Le tag `jalon-3` est posé sur le commit qui a passé les trois points précédents, pas avant.

## Ce qu'on ne sait pas encore

- L'adresse publique de l'application déployée et la date du dernier déploiement : à noter ici dès qu'elles existent.
- Si le cache `cache/` est accessible en écriture sur le serveur : à vérifier au premier essai en ligne.
