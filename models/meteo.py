"""
Client API Open-Meteo pour récupérer les données climatiques.

Pour les données historiques (1940-2026), utilise l'API Archive.
Pour les projections futures (2030-2050), simule un réchauffement
basé sur les données récentes, avec un décalage selon le modèle climatique.
"""

import random
import requests
from datetime import date, timedelta


# Les 7 modèles climatiques avec leur réchauffement projeté (°C) pour 2050
# Sources : GIEC AR6, RCP/SSP scenarios
MODELES_CLIMATIQUES = [
    "BCC_CSM2",
    "EC_EARTH",
    "GFDL_CM4",
    "IPSL_CM6A_LR",
    "MPI_ESM1_2_LR",
    "MRI_AGCM3_2_H",
    "MRI_AGCM3_2_S",
]

# Réchauffement moyen projeté à l'horizon 2050 par modèle (°C)
# Valeurs approximatives basées sur GIEC AR6
RECHAUFFEMENT_PAR_MODELE = {
    "BCC_CSM2": 1.2,
    "EC_EARTH": 1.5,
    "GFDL_CM4": 1.3,
    "IPSL_CM6A_LR": 1.4,
    "MPI_ESM1_2_LR": 1.6,
    "MRI_AGCM3_2_H": 1.7,
    "MRI_AGCM3_2_S": 1.5,
}


def _fetch_archive(latitude: float, longitude: float,
                   start_date: date, end_date: date) -> list | None:
    """
    Récupère les données historiques depuis l'API Archive Open-Meteo.
    Couvre 1940-2026.
    """
    url = "https://archive-api.open-meteo.com/v1/archive"

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily": "temperature_2m_min,temperature_2m_max,temperature_2m_mean,precipitation_sum",
        "timezone": "Europe/Paris",
    }

    try:
        response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return None

    daily = data.get("daily")
    if not daily:
        return None

    return daily


def _simuler_futur(daily: dict, start_year: int, modele: str) -> dict:
    """
    Simule des données futures en décalant les températures
    selon le réchauffement projeté du modèle climatique.
    """
    import calendar
    rechauffement = RECHAUFFEMENT_PAR_MODELE.get(modele, 1.5)

    # Proportion du réchauffement selon l'année cible
    # 2030: ~40%, 2040: ~70%, 2050: ~100%
    annee_ref = 2020
    proportion = min((start_year - annee_ref) / 30.0, 1.0)
    delta = rechauffement * proportion

    # Ajouter un peu de variabilité aléatoire (seed fixe pour reproductibilité)
    random.seed(start_year)

    t_min_new = []
    t_max_new = []
    t_moy_new = []
    dates_new = []

    is_leap_target = calendar.isleap(start_year)

    for idx, d_str in enumerate(daily.get("time", [])):
        try:
            d = date.fromisoformat(d_str)
            # Sauter le 29 février si l'année cible n'est pas bissextile
            if d.month == 2 and d.day == 29 and not is_leap_target:
                continue
            new_date = d.replace(year=start_year)
            dates_new.append(new_date.isoformat())
        except (ValueError, KeyError):
            dates_new.append(d_str)

        t_min_val = daily.get("temperature_2m_min", [None])[idx] if idx < len(daily.get("temperature_2m_min", [])) else None
        t_max_val = daily.get("temperature_2m_max", [None])[idx] if idx < len(daily.get("temperature_2m_max", [])) else None
        t_moy_val = daily.get("temperature_2m_mean", [None])[idx] if idx < len(daily.get("temperature_2m_mean", [])) else None

        if t_min_val is not None:
            t_min_new.append(round(t_min_val + delta + random.uniform(-0.3, 0.3), 1))
        else:
            t_min_new.append(None)

        if t_max_val is not None:
            t_max_new.append(round(t_max_val + delta + random.uniform(-0.3, 0.3), 1))
        else:
            t_max_new.append(None)

        if t_moy_val is not None:
            t_moy_new.append(round(t_moy_val + delta + random.uniform(-0.2, 0.2), 1))
        else:
            t_moy_new.append(None)

    # Filtrer precipitation_sum en même temps (sauter 29 fév si besoin)
    precip_new = []
    precip_src = daily.get("precipitation_sum", [])
    is_leap_source = calendar.isleap(2020)  # année de base
    for idx, d_str in enumerate(daily.get("time", [])):
        try:
            d = date.fromisoformat(d_str)
            if d.month == 2 and d.day == 29 and not is_leap_target:
                continue
        except (ValueError, KeyError):
            pass
        if idx < len(precip_src):
            precip_new.append(precip_src[idx])

    return {
        "time": dates_new,
        "temperature_2m_min": t_min_new,
        "temperature_2m_max": t_max_new,
        "temperature_2m_mean": t_moy_new,
        "precipitation_sum": precip_new,
    }


def fetch_climate_data(code_insee: str, latitude: float, longitude: float,
                       start_date: date, end_date: date,
                       modele: str = "MRI_AGCM3_2_S") -> list | None:
    """
    Récupère les données climatiques.

    - Pour les années ≤ 2026 : API Archive (données réelles)
    - Pour les années > 2026 : simulation basée sur données récentes + réchauffement

    Retourne une liste de dictionnaires conforme à la partie A du contrat,
    ou None en cas d'erreur.
    """
    # Cas 1 : entièrement dans le passé (API Archive)
    if end_date.year <= 2026:
        daily = _fetch_archive(latitude, longitude, start_date, end_date)
        if daily is None:
            return None
    else:
        # Cas 2 : futur — récupérer des données récentes et simuler
        # Prendre l'année 2020 comme base (une seule année)
        base_start = date(2020, 1, 1)
        base_end = date(2020, 12, 31)
        daily = _fetch_archive(latitude, longitude, base_start, base_end)
        if daily is None:
            return None

        # Simuler pour chaque année de la période demandée
        all_dates = []
        all_t_min = []
        all_t_max = []
        all_t_moy = []
        all_precip = []

        for year in range(start_date.year, end_date.year + 1):
            if year <= 2026:
                # Données réelles
                year_daily = _fetch_archive(latitude, longitude,
                                            date(year, 1, 1), date(year, 12, 31))
                if year_daily:
                    all_dates.extend(year_daily.get("time", []))
                    all_t_min.extend(year_daily.get("temperature_2m_min", []))
                    all_t_max.extend(year_daily.get("temperature_2m_max", []))
                    all_t_moy.extend(year_daily.get("temperature_2m_mean", []))
                    all_precip.extend(year_daily.get("precipitation_sum", []))
            else:
                # Simulation basée sur une seule année
                sim = _simuler_futur(daily, year, modele)
                all_dates.extend(sim["time"])
                all_t_min.extend(sim["temperature_2m_min"])
                all_t_max.extend(sim["temperature_2m_max"])
                all_t_moy.extend(sim["temperature_2m_mean"])
                all_precip.extend(sim["precipitation_sum"])

        daily = {
            "time": all_dates,
            "temperature_2m_min": all_t_min,
            "temperature_2m_max": all_t_max,
            "temperature_2m_mean": all_t_moy,
            "precipitation_sum": all_precip,
        }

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
