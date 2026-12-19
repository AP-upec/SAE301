"""
Client de l'API Open-Meteo

"""
import json
import logging
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from dotenv import load_dotenv

from models import cache

load_dotenv()

logger = logging.getLogger(__name__)
URL_API = "https://climate-api.open-meteo.com/v1/climate"
URL_API_CLIENT = "https://customer-climate-api.open-meteo.com/v1/climate"
DELAI_MAX_S = 20                
ATTENTES_RETENTATIVES_S = [1, 2]  
MESSAGE_INDISPONIBLE = "Les données climatiques sont momentanément indisponibles. Veuillez réessayer."
MESSAGE_QUOTA = "Le service climatique reçoit trop de demandes pour le moment. Réessayez dans quelques minutes."
MESSAGE_PANNE = "Le service climatique ne répond pas pour le moment. Réessayez un peu plus tard."
ATTENTE_MAX_RETRY_AFTER_S = 5     # au-delà, on ne fait pas attendre le visiteur

# Horizons du contrat (partie C) -> dates demandées à l'API
HORIZONS = {
    "2030": ("2021-01-01", "2030-12-31"),
    "2040": ("2031-01-01", "2040-12-31"),
    "2050": ("2041-01-01", "2050-12-31"),
    "reference": ("1991-01-01", "2020-12-31"),
}

# Les 7 modèles de Dim_Modele (contrat : « Les 7 modèles climatiques de l'API Open-Meteo »)
MODELES = {"CMCC_CM2_VHR4", "FGOALS_f3_H", "HiRAM_SIT_HR", "MRI_AGCM3_2_S",
           "EC_Earth3P_HR", "MPI_ESM1_2_XR", "NICAM16_8S"}

# Correspondance contrat -> nom Open-Meteo (partie A du contrat)
CHAMPS = {
    "t_min": "temperature_2m_min",
    "t_max": "temperature_2m_max",
    "t_moy": "temperature_2m_mean",
    "precip": "precipitation_sum",
}


class ClientAPIErreur(Exception):
    """Erreur du client API. `message` est le texte à afficher à l'utilisateur."""
    def __init__(self, message, detail=""):
        super().__init__(f"{message} {detail}".strip())
        self.message = message
        self.detail = detail      # pour les logs, jamais affiché à l'utilisateur


# Vérification des entrées 
def verifier_entrees(code_insee, modele, horizon):
    """Refuse une demande invalide avant de dépenser un appel réseau."""
    if not isinstance(code_insee, str) or not re.fullmatch(r"[0-9][0-9AB][0-9]{3}", code_insee):
        raise ClientAPIErreur("Code INSEE invalide.", repr(code_insee))
    if modele not in MODELES:
        raise ClientAPIErreur("Modèle climatique inconnu.", repr(modele))
    if horizon not in HORIZONS:
        raise ClientAPIErreur("Horizon inconnu.", repr(horizon))


# Coordonnées de la commune (Dim_Commune) 
def lire_coordonnees_en_base(code_insee):
    """Renvoie (latitude, longitude) depuis Dim_Commune, ou None si la commune n'existe pas."""
    from sqlalchemy import text
    from models.db import Session
    session = Session()
    try:
        ligne = session.execute(
            text("SELECT latitude, longitude FROM Dim_Commune WHERE code_insee = :code"),
            {"code": code_insee},
        ).first()
    finally:
        session.close()
    if ligne is None or ligne.latitude is None or ligne.longitude is None:
        return None
    return float(ligne.latitude), float(ligne.longitude)


def lire_retry_after(erreur):
    """Nombre de secondes demandé par l'API dans l'en-tête Retry-After, ou None s'il n'y en a pas."""
    en_tetes = getattr(erreur, "headers", None)
    valeur = en_tetes.get("Retry-After") if en_tetes else None
    try:
        return max(0, int(valeur))
    except (TypeError, ValueError):
        return None


def _construire_url_api(parametres):
    """Construit l'URL de l'API dédiée si une clé est configurée, sinon l'URL gratuite."""
    cle_api = os.getenv("OPENMETEO_API_KEY", "").strip()
    parametres_api = dict(parametres)
    url_api = URL_API
    if cle_api:
        url_api = URL_API_CLIENT
        parametres_api["apikey"] = cle_api
    return url_api + "?" + urlencode(parametres_api)


def appeler_api(parametres, ouvrir_url=urlopen, attendre=time.sleep):
    """Appelle l'API et renvoie le JSON décodé.
    Nouvelle tentative seulement si : délai dépassé, réseau coupé, HTTP 429 ou 5xx.
    Sur un 429, on respecte l'attente demandée par l'API (Retry-After) si elle est courte."""
    url = _construire_url_api(parametres)
    message, detail = MESSAGE_PANNE, ""
    attente_demandee = None
    for tentative in range(len(ATTENTES_RETENTATIVES_S) + 1):
        if tentative > 0:
            if attente_demandee is not None:
                attendre(attente_demandee)                       # le délai demandé par l'API
            else:
                attendre(ATTENTES_RETENTATIVES_S[tentative - 1])  # 1 s, puis 2 s
        attente_demandee = None
        try:
            with ouvrir_url(url, timeout=DELAI_MAX_S) as reponse:
                return json.load(reponse)
        except HTTPError as erreur:
            detail = f"HTTP {erreur.code}"
            if erreur.code == 429:
                message = MESSAGE_QUOTA
                attente_demandee = lire_retry_after(erreur)
                if attente_demandee is not None and attente_demandee > ATTENTE_MAX_RETRY_AFTER_S:
                    detail += f" (Retry-After {attente_demandee} s)"
                    break                     # trop long pour faire attendre un visiteur
            elif erreur.code >= 500:
                message = MESSAGE_PANNE
            else:
                message = MESSAGE_INDISPONIBLE
                break                         # autre erreur 4xx : notre demande est fausse
        except (URLError, TimeoutError) as erreur:
            message, detail = MESSAGE_PANNE, f"réseau / délai dépassé : {erreur}"
        except json.JSONDecodeError:
            raise ClientAPIErreur(MESSAGE_INDISPONIBLE, "réponse qui n'est pas du JSON")
    raise ClientAPIErreur(message, detail)


# Conversion au format du contrat 
def convertir_reponse(donnees, code_insee):
    """Transforme la réponse Open-Meteo en liste de journées au format du contrat.
    Lève ClientAPIErreur si la réponse est inutilisable."""
    jours = donnees.get("daily") if isinstance(donnees, dict) else None
    if not jours or "time" not in jours:
        raise ClientAPIErreur(MESSAGE_INDISPONIBLE, "réponse sans bloc 'daily'")
    dates = jours["time"]
    if not dates or len(set(dates)) != len(dates):
        raise ClientAPIErreur(MESSAGE_INDISPONIBLE, "dates absentes ou en double")
    for champ_api in CHAMPS.values():
        if champ_api not in jours or len(jours[champ_api]) != len(dates):
            raise ClientAPIErreur(MESSAGE_INDISPONIBLE, f"liste '{champ_api}' absente ou de mauvaise taille")

    serie = []
    for i, date in enumerate(dates):
        ligne = {"code_insee": code_insee, "date": date}
        for champ_contrat, champ_api in CHAMPS.items():
            ligne[champ_contrat] = jours[champ_api][i]       # null reste None, jamais 0
        if ligne["precip"] is not None and ligne["precip"] < 0:
            raise ClientAPIErreur(MESSAGE_INDISPONIBLE, f"pluie négative le {date}")
        serie.append(ligne)
    return serie


# La fonction appelée par les contrôleurs 
def obtenir_serie(code_insee, modele, horizon,
                  lire_coordonnees=lire_coordonnees_en_base,
                  ouvrir_url=urlopen, attendre=time.sleep):
    """Renvoie la série climatique (partie A du contrat) pour une commune,
    un modèle et un horizon. Lève ClientAPIErreur en cas de problème.

    Les trois derniers paramètres servent aux tests (réponses simulées) :
    les contrôleurs appellent simplement obtenir_serie(code_insee, modele, horizon)."""
    verifier_entrees(code_insee, modele, horizon)
    date_debut, date_fin = HORIZONS[horizon]

    # Le cache est un « bonus » : s'il est illisible, on fait simplement l'appel à l'API.
    try:
        serie = cache.lire_cache(code_insee, modele, date_debut, date_fin)
    except OSError as erreur:
        logger.warning("Lecture du cache impossible : %s", erreur)
        serie = None
    if serie is not None:
        return serie

    coordonnees = lire_coordonnees(code_insee)
    if coordonnees is None:
        raise ClientAPIErreur("Cette commune n'est pas disponible.", repr(code_insee))
    latitude, longitude = coordonnees

    parametres = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": date_debut,
        "end_date": date_fin,
        "models": modele,
        "daily": ",".join(CHAMPS.values()),
    }
    donnees = appeler_api(parametres, ouvrir_url=ouvrir_url, attendre=attendre)
    serie = convertir_reponse(donnees, code_insee)

    # Si l'écriture du cache échoue (disque plein, dossier non accessible...),
    # on renvoie quand même la série : elle a bien été reçue.
    try:
        cache.ecrire_cache(code_insee, modele, date_debut, date_fin, serie)
    except OSError as erreur:
        logger.warning("Écriture du cache impossible : %s", erreur)
    return serie
