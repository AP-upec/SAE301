"""

Tests du cache (plan de tests DEV, test 11 et cas limites). Lancer : python -m tests.test_cache.py

"""

import os
import time
import models.cache as cache

# On travaille dans un dossier de test pour ne pas toucher au vrai cache
cache.DOSSIER_CACHE = cache.DOSSIER_CACHE.parent / "cache_test"

SERIE = [{"code_insee": "51454", "date": "2049-04-01", "t_min": 2.8,
          "t_max": 12.0, "t_moy": 7.3, "precip": None}]
CLE = ("51454", "MRI_AGCM3_2_S", "2041-01-01", "2050-12-31")


def nettoyer():
    if cache.DOSSIER_CACHE.exists():
        for f in cache.DOSSIER_CACHE.iterdir():
            f.unlink()
        cache.DOSSIER_CACHE.rmdir()


nettoyer()

# 1. Cache vide -> None
assert cache.lire_cache(*CLE) is None
print("TEST 1 : cache vide -> None OK")

# 2. Écrire puis relire -> même série, et None reste None (jamais 0)
cache.ecrire_cache(*CLE, SERIE)
assert cache.lire_cache(*CLE) == SERIE
assert cache.lire_cache(*CLE)[0]["precip"] is None
print("TEST 2 : écriture puis lecture OK")

# 3. Code INSEE qui commence par 0 -> conservé
cle_ain = ("01001", "MRI_AGCM3_2_S", "2041-01-01", "2050-12-31")
cache.ecrire_cache(*cle_ain, SERIE)
assert (cache.DOSSIER_CACHE / "01001_MRI_AGCM3_2_S_2041-01-01_2050-12-31.json").exists()
print("TEST 3 : code INSEE '01001' conservé OK")

# 4. Fichier expiré (plus de 24 h) -> None et fichier supprimé
fichier = cache._chemin(*CLE)
vieux = time.time() - cache.DUREE_VALIDITE_S - 60
os.utime(fichier, (vieux, vieux))
assert cache.lire_cache(*CLE) is None
assert not fichier.exists()
print("TEST 4 : série expirée -> None OK")

# 5. Fichier abîmé -> None (on refera l'appel)
cache.ecrire_cache(*CLE, SERIE)
cache._chemin(*CLE).write_text("{pas du json", encoding="utf-8")
assert cache.lire_cache(*CLE) is None
print("TEST 5 : fichier abîmé -> None OK")

# 6. Clé invalide -> refusée (pas de nom de fichier dangereux)
for mauvaise in [("1234", *CLE[1:]), ("../..", *CLE[1:]), ("51454", "../x", *CLE[2:])]:
    try:
        cache.lire_cache(*mauvaise)
        raise AssertionError(f"clé acceptée à tort : {mauvaise}")
    except ValueError:
        pass
print("TEST 6 : clés invalides refusées OK")

# 7. Plafond de taille -> les plus anciens fichiers sont supprimés
ancien_max = cache.TAILLE_MAX_OCTETS
cache.TAILLE_MAX_OCTETS = 1
cache.ecrire_cache("51454", "MRI_AGCM3_2_S", "2031-01-01", "2040-12-31", SERIE)
cache.ecrire_cache("51454", "MRI_AGCM3_2_S", "2021-01-01", "2030-12-31", SERIE)
assert len(list(cache.DOSSIER_CACHE.glob("*.json"))) == 1
cache.TAILLE_MAX_OCTETS = ancien_max
print("TEST 7 : plafond de taille respecté OK")

nettoyer()
print("\nTous les tests du cache sont passés.")
