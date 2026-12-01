# Fiche de revue — sprint 1

Équipe 06 · SAÉ 3.01 « Climat & Cultures » · version 1 du 01/12/2026

**Périmètre relu** : 1 commune (Reims, 51454), 1 culture (vigne), 1 indicateur (`jours_gel`), 1 modèle (`MRI_AGCM3_2_S`), horizon 2050.

Les colonnes « Observé » et « Preuve » se remplissent pendant la revue : date, nom de la personne, valeur lue.

| # | Ce qu'on vérifie | Comment | Résultat attendu | Observé | Preuve |
|---|---|---|---|---|---|
| 1 | La série de Reims arrive de l'API | `python -m scripts.essai_client_reel` (depuis la racine) | une ligne « 2050 : N journées (du 2041-01-01 au 2050-12-31) », sans « ÉCHEC » ; le format des lignes est vérifié par `tests/test_client_api.py` | | |
| 2 | La valeur de `jours_gel` est juste | recalcul indépendant (voir plus bas) sur la même série | même valeur que celle affichée | | |
| 3 | Le seuil de gel vient de la base | `python data/test_seuils_base.py` | 6 tests réussis, dont « changer le seuil en base change le résultat » | | |
| 4 | Le résultat est bien enregistré | requête en étoile `sql/requete_etoile.sql` après un calcul | une ligne `jours_gel`, `vigne`, `2050`, `MRI_AGCM3_2_S`, avec la valeur et le verdict affichés | | |
| 5 | Les cas limites du calcul | `python data/test_calcul_indicateurs.py` | 31 tests réussis, code de sortie 0 | | |
| 6 | Les tests savent échouer | `python data/preuve_mutation.py` | « 13 règle(s) cassée(s) détectée(s) sur 13 » | | |
| 7 | L'application déployée fait tout le chemin | depuis une autre machine : Reims, vigne, 2050 | une valeur de `jours_gel`, son unité (jours), son verdict | | |
| 8 | Une panne est annoncée sans valeur inventée | couper le réseau ou saisir une commune inexistante | un message clair, aucune valeur affichée | | |
| 9 | Chaque chiffre affiché a une origine | relire l'écran | série : Open-Meteo, modèle `MRI_AGCM3_2_S` ; seuil de gel de la vigne : −2 °C, référentiel sourcé | | |
| 10 | Aucun secret ni traceur d'adresse web (paramètres « utm ») dans l'archive | `python scripts/verifier_archive.py` | aucun problème signalé | | |

## Règle du gel utilisée par le calcul

Un jour compte comme jour de gel quand `t_min` est **strictement inférieure** au seuil de la culture (vigne : −2 °C) ; une journée
exactement à −2,0 °C n'est donc pas un jour de gel. Seule la fenêtre du 1ᵉʳ avril au 31 octobre est comptée. La valeur affichée est
la moyenne, sur les années de la période (2041-2050), du nombre de jours de gel de chaque année.

## Recalcul indépendant (point 2)

À lancer sur la série affichée, enregistrée dans un fichier JSON au format du contrat. Il ne réutilise pas le module de calcul.

```python
import json
from collections import Counter

serie = json.load(open("echantillons/serie_51454_MRI_AGCM3_2_S.json"))     # ou la série de la revue
gel, annees = Counter(), set()
for jour in serie:
    annee, mois, j = map(int, jour["date"].split("-"))
    if (mois, j) < (4, 1) or (mois, j) > (10, 31) or jour["t_min"] is None:
        continue                                      # hors saison, ou valeur manquante
    annees.add(annee)
    gel[annee] += jour["t_min"] < -2
print(sum(gel.values()) / len(annees))
```

Sur l'échantillon actuel de DEV (7 jours d'avril 2049), le résultat est 0,0 : l'application doit afficher la même valeur.

## Décision

| Date | Relue par | Résultat (conforme / réserves) | Réserves |
|---|---|---|---|
| | | | |
