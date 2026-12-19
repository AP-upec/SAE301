"""

Tests du client API avec des réponses SIMULÉES (pas de réseau, pas de base).
Correspond aux tests 3 à 11 du plan de tests de la conception DEV.
Lancer : python -m tests.test_client_api.py

"""

import io
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import models.cache as cache
import models.client_api as client
from models.client_api import ClientAPIErreur, obtenir_serie

cache.DOSSIER_CACHE = cache.DOSSIER_CACHE.parent / "cache_test"


def vider_cache():
    if cache.DOSSIER_CACHE.exists():
        for f in cache.DOSSIER_CACHE.iterdir():
            f.unlink()
        cache.DOSSIER_CACHE.rmdir()


def reponse(t_min=(2.8, 5.6), precip=(0.91, 10.57), dates=("2049-04-01", "2049-04-02")):
    """Fabrique une réponse Open-Meteo simulée."""
    return {"daily": {"time": list(dates), "temperature_2m_min": list(t_min),
                      "temperature_2m_max": [12.0, 13.9], "temperature_2m_mean": [7.3, 10.8],
                      "precipitation_sum": list(precip)}}


class FausseAPI:
    """Remplace urlopen : renvoie (ou lève) les éléments de `scenario` dans l'ordre."""
    def __init__(self, *scenario):
        self.scenario = list(scenario)
        self.nb_appels = 0
        self.urls = []

    def __call__(self, url, timeout):
        self.nb_appels += 1
        self.urls.append(url)
        element = self.scenario.pop(0)
        if isinstance(element, Exception):
            raise element
        return io.BytesIO(json.dumps(element).encode("utf-8"))


REIMS = lambda code: (49.2583, 4.0317)
SANS_ATTENTE = lambda secondes: None
M = "MRI_AGCM3_2_S"


def appeler(api, code="51454", modele=M, horizon="2050", coord=REIMS):
    return obtenir_serie(code, modele, horizon, lire_coordonnees=coord,
                         ouvrir_url=api, attendre=SANS_ATTENTE)


def doit_echouer(fonction):
    try:
        fonction()
    except ClientAPIErreur as e:
        return e
    raise AssertionError("une ClientAPIErreur était attendue")


vider_cache()

# Demande correcte : 6 champs du contrat, dans l'ordre
s = appeler(FausseAPI(reponse()))
assert len(s) == 2 and list(s[0].keys()) == ["code_insee", "date", "t_min", "t_max", "t_moy", "precip"]
print("TEST 1-2 : demande correcte, format du contrat OK")

# Test 3 : code INSEE commençant par 0
vider_cache()
s = appeler(FausseAPI(reponse()), code="01001")
assert s[0]["code_insee"] == "01001"
print("TEST 3 : code INSEE '01001' conservé OK")

# Test 4 : température manquante -> None, jamais 0
vider_cache()
s = appeler(FausseAPI(reponse(t_min=(None, 5.6))))
assert s[0]["t_min"] is None
print("TEST 4 : valeur manquante reste null OK")

# Test 5 : précipitation négative -> rejet
vider_cache()
doit_echouer(lambda: appeler(FausseAPI(reponse(precip=(-1.0, 2.0)))))
print("TEST 5 : pluie négative rejetée OK")

# Test 6 : dates en double -> rejet
doit_echouer(lambda: appeler(FausseAPI(reponse(dates=("2049-04-01", "2049-04-01")))))
print("TEST 6 : dates en double rejetées OK")

# Tests 7 et 8 : code INSEE / modèle invalides -> refusés AVANT tout appel réseau
for code, modele in [("1234", M), ("abcde", M), ("51454", "FAUX_MODELE")]:
    api = FausseAPI()
    doit_echouer(lambda: appeler(api, code=code, modele=modele))
    assert api.nb_appels == 0
print("TEST 7-8 : entrées invalides refusées sans appel réseau OK")

# Test 9 : API indisponible (délai dépassé 3 fois) -> message clair
api = FausseAPI(URLError("timeout"), URLError("timeout"), URLError("timeout"))
e = doit_echouer(lambda: appeler(api))
assert e.message == client.MESSAGE_PANNE and api.nb_appels == 3
print("TEST 9 : API indisponible -> message clair après 3 essais OK")

# Test 10 : HTTP 429 puis réponse correcte -> la nouvelle tentative réussit
api = FausseAPI(HTTPError("url", 429, "Too Many Requests", None, None), reponse())
assert len(appeler(api)) == 2 and api.nb_appels == 2
print("TEST 10 : 429 puis succès OK")

# Erreur 400 -> pas de nouvelle tentative
vider_cache()
api = FausseAPI(HTTPError("url", 400, "Bad Request", None, None))
doit_echouer(lambda: appeler(api))
assert api.nb_appels == 1
print("TEST 10 bis : erreur 400 -> pas de nouvelle tentative OK")

# Test 11 : deux demandes identiques -> un seul appel réseau
vider_cache()
api = FausseAPI(reponse())
appeler(api)
appeler(api)
assert api.nb_appels == 1
print("TEST 11 : la 2e demande vient du cache OK")

# Commune absente de Dim_Commune -> message, pas d'appel
vider_cache()
api = FausseAPI()
doit_echouer(lambda: appeler(api, coord=lambda code: None))
assert api.nb_appels == 0
print("TEST 12 : commune inconnue -> refusée sans appel OK")

# Test 13 : écriture du cache impossible -> la série est quand même renvoyée
vider_cache()
ecrire_original = cache.ecrire_cache


def ecrire_qui_echoue(*args, **kwargs):
    raise OSError("disque plein (simulé)")


cache.ecrire_cache = ecrire_qui_echoue
try:
    s = appeler(FausseAPI(reponse()))
    assert len(s) == 2
finally:
    cache.ecrire_cache = ecrire_original
print("TEST 13 : écriture du cache impossible -> série quand même renvoyée OK")

# Test 14 : lecture du cache impossible -> on appelle simplement l'API
lire_original = cache.lire_cache


def lire_qui_echoue(*args, **kwargs):
    raise OSError("dossier illisible (simulé)")


cache.lire_cache = lire_qui_echoue
try:
    api = FausseAPI(reponse())
    assert len(appeler(api)) == 2 and api.nb_appels == 1
finally:
    cache.lire_cache = lire_original
print("TEST 14 : lecture du cache impossible -> appel à l'API OK")

# Test 15 : 429 avec un Retry-After long -> on s'arrête tout de suite, message « trop de demandes »
vider_cache()
api = FausseAPI(HTTPError("url", 429, "Too Many Requests", {"Retry-After": "120"}, None))
e = doit_echouer(lambda: appeler(api))
assert e.message == client.MESSAGE_QUOTA and api.nb_appels == 1
print("TEST 15 : 429 avec Retry-After long -> arrêt et message de quota OK")

# Test 16 : 429 avec un Retry-After court -> on attend ce délai-là, puis on réessaie
vider_cache()
attentes = []
api = FausseAPI(HTTPError("url", 429, "Too Many Requests", {"Retry-After": "2"}, None), reponse())
s = obtenir_serie("51454", M, "2050", lire_coordonnees=REIMS, ouvrir_url=api, attendre=attentes.append)
assert len(s) == 2 and attentes == [2]
print("TEST 16 : 429 avec Retry-After court -> attente respectée puis succès OK")

# Test 17 : erreur 503 répétée -> message « le service ne répond pas »
vider_cache()
api = FausseAPI(*[HTTPError("url", 503, "Service Unavailable", None, None)] * 3)
e = doit_echouer(lambda: appeler(api))
assert e.message == client.MESSAGE_PANNE and api.nb_appels == 3
print("TEST 17 : erreur 503 -> message de panne après 3 essais OK")

# La clé sélectionne l'endpoint réservé et reste dans la requête serveur.
vider_cache()
api = FausseAPI(reponse())
with patch.dict(os.environ, {"OPENMETEO_API_KEY": "cle-test-factice"}):
    appeler(api)
url = urlsplit(api.urls[0])
assert url.netloc == "customer-climate-api.open-meteo.com"
assert parse_qs(url.query)["apikey"] == ["cle-test-factice"]
print("TEST 18 : clé configurée -> endpoint client et paramètre apikey OK")

# Sans clé, le client reste sur l'API gratuite et n'envoie pas de paramètre apikey.
vider_cache()
api = FausseAPI(reponse())
with patch.dict(os.environ, {}, clear=True):
    appeler(api)
url = urlsplit(api.urls[0])
assert url.netloc == "climate-api.open-meteo.com"
assert "apikey" not in parse_qs(url.query)
print("TEST 19 : clé absente -> repli API gratuite sans apikey OK")

vider_cache()
print("\nTous les tests du client API sont passés.")
