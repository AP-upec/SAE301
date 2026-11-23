"""
Client API Open-Meteo pour récupérer les données climatiques.

Récupère les séries de température et précipitation pour une commune
et une période donnée, en utilisant l'API Open-Meteo.
"""

import requests
from datetime import date, timedelta


# Les 7 modèles climatiques supportés par Open-Meteo
MODELES_CLIMATIQUES = [
    "BCC_CSM2",
    "EC_EARTH",
    "GFDL_CM4",
    "IPSL_CM6A_LR",
    "MPI_ESM1_2_LR",
    "MRI_AGCM3_2_H",
    "MRI_AGCM3_2_S",
]


def fetch_climate_data(code_insee: str, latitude: float, longitude: float,
                       start_date: date, end_date: date,
                       modele: str = "MRI_AGCM3_2_S") -> list | None:
    """
    Récupère les données climatiques depuis l'API Open-Meteo.

    Retourne une liste de dictionnaires conforme à la partie A du contrat,
    ou None en cas d'erreur.
    """
    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily": "temperature_2m_min,temperature_2m_max,temperature_2m_mean,precipitation_sum",
        "timezone": "auto",
    }

    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return None

    daily = data.get("daily")
    if not daily:
        return None

    dates = daily.get("time", [])
    t_min = daily.get("temperature_2m_min", [])
    t_max = daily.get("temperature_2m_max", [])
    t_moy = daily.get("temperature_2m_mean", [])
    precip = daily.get("precipitation_sum", [])

    serie = []
    for i, date_str in enumerate(dates):
        ligne = {
            "code_insee": code_insee,
            "date": date_str,
            "t_min": t_min[i] if i < len(t_min) else None,
            "t_max": t_max[i] if i < len(t_max) else None,
            "t_moy": t_moy[i] if i < len(t_moy) else None,
            "precip": precip[i] if i < len(precip) else None,
        }
        serie.append(ligne)

    return serie


def get_modeles() -> list:
    """Retourne la liste des modèles climatiques disponibles."""
    return MODELES_CLIMATIQUES.copy()
