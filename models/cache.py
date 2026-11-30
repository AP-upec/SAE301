"""
Cache des séries climatiques

Une série déjà demandée à Open-Meteo est gardée 24 h dans un fichier JSON,
pour ne pas refaire le même appel réseau.
  - clé du cache : (code INSEE, modèle, date de début, date de fin)
  - un fichier par clé, dans le dossier cache/ (exclu de Git)
  - le cache ne contient que des données climatiques publiques :
    aucune donnée personnelle, donc il n'est pas concerné par le RGPD.

"""
import json
import re
import time
from pathlib import Path

DOSSIER_CACHE = Path(__file__).resolve().parent.parent / "cache"
DUREE_VALIDITE_S = 24 * 60 * 60        
TAILLE_MAX_OCTETS = 20 * 1024 * 1024    

# Formats acceptés pour chaque morceau de la clé (évite tout nom de fichier bizarre)
_FORMATS = {
    "code_insee": r"[0-9][0-9AB][0-9]{3}",   
    "modele": r"[A-Za-z0-9_]+",              
    "date": r"\d{4}-\d{2}-\d{2}",           
}


def _chemin(code_insee, modele, date_debut, date_fin):
    """Construit le chemin du fichier de cache pour une clé, après vérification."""
    valeurs = [("code_insee", code_insee), ("modele", modele),
               ("date", date_debut), ("date", date_fin)]
    for nom, valeur in valeurs:
        if not isinstance(valeur, str) or not re.fullmatch(_FORMATS[nom], valeur):
            raise ValueError(f"Clé de cache invalide ({nom}) : {valeur!r}")
    return DOSSIER_CACHE / f"{code_insee}_{modele}_{date_debut}_{date_fin}.json"


def _est_expire(fichier):
    return time.time() - fichier.stat().st_mtime > DUREE_VALIDITE_S


def lire_cache(code_insee, modele, date_debut, date_fin):
    """Renvoie la série en cache, ou None si elle est absente, expirée ou abîmée."""
    fichier = _chemin(code_insee, modele, date_debut, date_fin)
    if not fichier.exists():
        return None
    if _est_expire(fichier):
        fichier.unlink(missing_ok=True)
        return None
    try:
        with open(fichier, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        fichier.unlink(missing_ok=True)   # fichier abîmé : on le jette, on refera l'appel
        return None


def ecrire_cache(code_insee, modele, date_debut, date_fin, serie):
    """Enregistre une série (liste de journées au format de la partie A du contrat)."""
    fichier = _chemin(code_insee, modele, date_debut, date_fin)
    DOSSIER_CACHE.mkdir(exist_ok=True)
    purger_cache()
    # On écrit d'abord dans un fichier temporaire, puis on le renomme :
    # si l'écriture est interrompue, on ne laisse jamais un JSON à moitié écrit.
    temporaire = fichier.with_suffix(".tmp")
    with open(temporaire, "w", encoding="utf-8") as f:
        json.dump(serie, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    temporaire.replace(fichier)


def purger_cache():
    """Supprime les fichiers expirés, puis les plus anciens si le cache dépasse
    TAILLE_MAX_OCTETS. Renvoie le nombre de fichiers supprimés."""
    if not DOSSIER_CACHE.exists():
        return 0
    supprimes = 0
    fichiers = []
    for fichier in DOSSIER_CACHE.glob("*.json"):
        if _est_expire(fichier):
            fichier.unlink(missing_ok=True)
            supprimes += 1
        else:
            fichiers.append(fichier)
    fichiers.sort(key=lambda f: f.stat().st_mtime)      
    taille = sum(f.stat().st_size for f in fichiers)
    while fichiers and taille > TAILLE_MAX_OCTETS:
        plus_ancien = fichiers.pop(0)
        taille -= plus_ancien.stat().st_size
        plus_ancien.unlink(missing_ok=True)
        supprimes += 1
    return supprimes
