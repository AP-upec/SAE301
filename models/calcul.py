"""
Fonction centrale de calcul des indicateurs climatiques.

Implémente les 5 indicateurs du contrat d'interface DEV ↔ DATA :
- jours_gel
- gdd (degrés-jours de croissance)
- stress_thermique
- bilan_hydrique
- viabilite (combine les 4 indicateurs)
"""

import math
from datetime import date
from sqlalchemy import text
from models.db import Session

# Horizons et périodes correspondantes (partie C du contrat)
HORIZON_PERIODE = {
    "2030": (2021, 2030),
    "2040": (2031, 2040),
    "2050": (2041, 2050),
    "reference": (1991, 2020),
}

# Indicateurs autorisés
INDICATEURS = ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique", "viabilite")

# Fenêtre de croissance MVP : 1er avril → 31 octobre (partie C)
FENETRE_DEBUT = (4, 1)    # mois, jour
FENETRE_FIN = (10, 31)    # mois, jour

# Seuils par défaut quand la base MySQL n'est pas disponible
# Sources : INRAE, DRIAS, littérature scientifique
CULTURES_SEUILS = {
    "vigne": {
        "id_culture": "vigne",
        "t_base_c": 10.0,
        "plafond_gdd_c": None,
        "gdd_maturite_cj": 2500.0,
        "seuil_gel_c": -2.0,
        "seuil_stress_thermique_c": 35.0,
        "besoin_eau_mm": 400.0,
    },
    "mais_grain": {
        "id_culture": "mais_grain",
        "t_base_c": 6.0,
        "plafond_gdd_c": 30.0,
        "gdd_maturite_cj": 2500.0,
        "seuil_gel_c": 0.0,
        "seuil_stress_thermique_c": 35.0,
        "besoin_eau_mm": 500.0,
    },
    "tournesol": {
        "id_culture": "tournesol",
        "t_base_c": 4.0,
        "plafond_gdd_c": None,
        "gdd_maturite_cj": 2200.0,
        "seuil_gel_c": -2.0,
        "seuil_stress_thermique_c": 35.0,
        "besoin_eau_mm": 450.0,
    },
    "ble_tendre": {
        "id_culture": "ble_tendre",
        "t_base_c": 4.0,
        "plafond_gdd_c": None,
        "gdd_maturite_cj": 1800.0,
        "seuil_gel_c": -2.0,
        "seuil_stress_thermique_c": 32.0,
        "besoin_eau_mm": 400.0,
    },
}

# Latitudes par défaut quand la base MySQL n'est pas disponible
COMMUNES_LATITUDE = {
    "51454": 49.2583,   # Reims
    "75056": 48.8566,   # Paris
    "69123": 45.7640,   # Lyon
    "33063": 44.8378,   # Bordeaux
    "13055": 43.2965,   # Marseille
    "34172": 43.6108,   # Montpellier
}


def _erreur(code: str, message: str) -> dict:
    """Retourne un objet d'erreur normalisé (partie D)."""
    return {"erreur": code, "message": message}


def _dans_fenetre(d: date) -> bool:
    """Retourne True si la date est dans la fenêtre de croissance (1er avril → 31 octobre)."""
    if (d.month, d.day) >= (FENETRE_DEBUT[0], FENETRE_DEBUT[1]) and \
       (d.month, d.day) <= (FENETRE_FIN[0], FENETRE_FIN[1]):
        return True
    return False


def _ra_extraterrestre(latitude: float, jour_julien: int) -> float:
    """
    Calcule le rayonnement extraterrestre Ra en mm/jour selon FAO-56.
    latitude en degrés décimaux, jour_julien = jour de l'année (1-366).
    """
    # Constantes
    pi = math.pi
    # Constante astronomique
    J = jour_julien
    # Angle solaire
    dr = 1 + 0.033 * math.cos(2 * pi * J / 365)
    # Déclinaison solaire
    delta = 0.409 * math.sin(2 * pi * J / 365 - 1.39)
    # Heure au lever du soleil (radians)
    lat_rad = pi * latitude / 180.0
    cos_omega_s = max(min(-math.tan(lat_rad) * math.tan(delta), 1.0), -1.0)
    omega_s = math.acos(cos_omega_s)
    # Rayonnement extraterrestre sur une surface horizontale (MJ/m²/jour)
    Ra_mj = (24 * 60 / pi) * dr * (
        omega_s * math.sin(lat_rad) * math.sin(delta) +
        math.sin(lat_rad) * math.cos(delta) * math.sin(omega_s)
    )
    # Conversion MJ/m²/jour → mm/jour (1 MJ/m² ≈ 0.408 mm d'eau évaporé)
    Ra_mm = Ra_mj * 0.408
    if Ra_mm < 0:
        Ra_mm = 0
    return Ra_mm


def _et0_hargreaves_samani(t_min: float, t_max: float, latitude: float, jour_julien: int) -> float:
    """
    Calcule l'ET0 par la formule de Hargreaves-Samani (FAO-56).
    ET0 = 0.0023 × (Tmoy + 17.8) × √(t_max − t_min) × Ra
    """
    if t_max < t_min:
        return -1  # invalide
    tmoy = (t_min + t_max) / 2
    ra = _ra_extraterrestre(latitude, jour_julien)
    et0 = 0.0023 * (tmoy + 17.8) * math.sqrt(t_max - t_min) * ra
    if et0 < 0:
        et0 = 0
    return et0


def _lire_culture(id_culture: str) -> dict | None:
    """Lit les seuils d'une culture dans Dim_Culture, ou utilise les données par défaut."""
    # Essayer la base d'abord
    try:
        session = Session()
        try:
            stmt = text("""
                SELECT id_culture, t_base_c, plafond_gdd_c, gdd_maturite_cj,
                       seuil_gel_c, seuil_stress_thermique_c, besoin_eau_mm
                FROM Dim_Culture WHERE id_culture = :id
            """)
            row = session.execute(stmt, {"id": id_culture}).first()
            if row:
                return {
                    "id_culture": row[0],
                    "t_base_c": row[1],
                    "plafond_gdd_c": row[2],
                    "gdd_maturite_cj": row[3],
                    "seuil_gel_c": row[4],
                    "seuil_stress_thermique_c": row[5],
                    "besoin_eau_mm": row[6],
                }
        finally:
            session.close()
    except Exception:
        pass

    # Tomber sur les données par défaut
    return CULTURES_SEUILS.get(str(id_culture))


def _lire_commune(code_insee: str) -> dict | None:
    """Lit la latitude d'une commune dans Dim_Commune, ou utilise les données par défaut."""
    # Essayer la base d'abord
    try:
        session = Session()
        try:
            stmt = text("SELECT code_insee, latitude FROM Dim_Commune WHERE code_insee = :code")
            row = session.execute(stmt, {"code": code_insee}).first()
            if row:
                return {"code_insee": row[0], "latitude": row[1]}
        finally:
            session.close()
    except Exception:
        pass

    # Tomber sur les données par défaut
    lat = COMMUNES_LATITUDE.get(code_insee)
    if lat is not None:
        return {"code_insee": code_insee, "latitude": lat}
    return None


def _verdict_jours_gel(valeur: float) -> str:
    """Verdict pour jours_gel (partie C)."""
    if valeur == 0:
        return "viable"
    elif valeur <= 3:
        return "a_risque"
    else:
        return "non_viable"


def _verdict_stress_thermique(valeur: float) -> str:
    """Verdict pour stress_thermique (partie C)."""
    if valeur <= 5:
        return "viable"
    elif valeur <= 15:
        return "a_risque"
    else:
        return "non_viable"


def _verdict_gdd(valeur: float, gdd_maturite_cj) -> str | None:
    """Verdict pour gdd (partie C)."""
    if gdd_maturite_cj is None:
        return None
    if valeur >= gdd_maturite_cj:
        return "viable"
    elif valeur >= 0.90 * gdd_maturite_cj:
        return "a_risque"
    else:
        return "non_viable"


def _verdict_bilan_hydrique(valeur: float, besoin_eau_mm: float) -> str:
    """Verdict pour bilan_hydrique (partie C)."""
    if valeur >= 0:
        return "viable"
    elif valeur >= -0.50 * besoin_eau_mm:
        return "a_risque"
    else:
        return "non_viable"


def _pire_verdict(verdicts: list) -> str:
    """Retourne le verdict le plus défavorable."""
    ordre = {"non_viable": 3, "a_risque": 2, "viable": 1}
    pire = "viable"
    for v in verdicts:
        if v is not None and ordre.get(v, 0) > ordre.get(pire, 0):
            pire = v
    return pire


def _calculer_jours_gel(serie: list, seuil_gel_c: float) -> tuple:
    """
    Calcule les jours de gel par année.
    Retourne (totaux_annuels, nb_jours_ignores_total).
    """
    annees = {}  # annee -> { 'total': int, 'ignores': int }
    for ligne in serie:
        try:
            d = date.fromisoformat(ligne["date"])
        except (ValueError, KeyError):
            continue
        if not _dans_fenetre(d):
            continue
        t_min = ligne.get("t_min")
        annee = d.year
        if annee not in annees:
            annees[annee] = {"total": 0, "ignores": 0}
        if t_min is None:
            annees[annee]["ignores"] += 1
        elif t_min < seuil_gel_c:  # inégalité stricte
            annees[annee]["total"] += 1
    return annees, sum(a["ignores"] for a in annees.values())


def _calculer_gdd(serie: list, t_base_c: float, plafond_gdd_c) -> tuple:
    """
    Calcule les degrés-jours de croissance par année.
    Retourne (totaux_annuels, nb_jours_ignores_total).
    """
    annees = {}
    for ligne in serie:
        try:
            d = date.fromisoformat(ligne["date"])
        except (ValueError, KeyError):
            continue
        if not _dans_fenetre(d):
            continue
        t_min = ligne.get("t_min")
        t_max = ligne.get("t_max")
        annee = d.year
        if annee not in annees:
            annees[annee] = {"total": 0.0, "ignores": 0}
        if t_min is None or t_max is None or t_max < t_min:
            annees[annee]["ignores"] += 1
            continue
        # Plafond
        t_eff = t_max if plafond_gdd_c is None else min(t_max, plafond_gdd_c)
        contribution = max((t_min + t_eff) / 2 - t_base_c, 0)
        annees[annee]["total"] += contribution
    return annees, sum(a["ignores"] for a in annees.values())


def _calculer_stress_thermique(serie: list, seuil_stress_thermique_c: float) -> tuple:
    """
    Calcule les jours de stress thermique par année.
    Retourne (totaux_annuels, nb_jours_ignores_total).
    """
    annees = {}
    for ligne in serie:
        try:
            d = date.fromisoformat(ligne["date"])
        except (ValueError, KeyError):
            continue
        if not _dans_fenetre(d):
            continue
        t_max = ligne.get("t_max")
        annee = d.year
        if annee not in annees:
            annees[annee] = {"total": 0, "ignores": 0}
        if t_max is None:
            annees[annee]["ignores"] += 1
        elif t_max > seuil_stress_thermique_c:  # inégalité stricte
            annees[annee]["total"] += 1
    return annees, sum(a["ignores"] for a in annees.values())


def _calculer_bilan_hydrique(serie: list, latitude: float) -> tuple:
    """
    Calcule le bilan hydrique (precip - ET0) par année.
    Retourne (totaux_annuels, nb_jours_ignores_total).
    """
    annees = {}
    for ligne in serie:
        try:
            d = date.fromisoformat(ligne["date"])
        except (ValueError, KeyError):
            continue
        if not _dans_fenetre(d):
            continue
        t_min = ligne.get("t_min")
        t_max = ligne.get("t_max")
        precip = ligne.get("precip")
        annee = d.year
        if annee not in annees:
            annees[annee] = {"total": 0.0, "ignores": 0}
        if t_min is None or t_max is None or precip is None or t_max < t_min:
            annees[annee]["ignores"] += 1
            continue
        et0 = _et0_hargreaves_samani(t_min, t_max, latitude, d.timetuple().tm_yday)
        contribution = precip - et0
        annees[annee]["total"] += contribution
    return annees, sum(a["ignores"] for a in annees.values())


def _moyenne_annuelle(annees: dict) -> tuple:
    """
    Calcule la moyenne arithmétique des totaux annuels.
    Retourne (valeur_moyenne, nb_annees, nb_jours_ignores).
    """
    if not annees:
        return None, 0, 0
    totaux = [a["total"] for a in annees.values()]
    nb_annees = len(annees)
    nb_jours_ignores = sum(a["ignores"] for a in annees.values())
    valeur = sum(totaux) / nb_annees
    return valeur, nb_annees, nb_jours_ignores


def _valider_serie(serie: list, horizon: str) -> tuple | None:
    """
    Valide la série climatique et filtre par période.
    Retourne (serie_filtree, code_insee) ou une erreur.
    """
    if not serie:
        return _erreur("SERIE_VIDE", "La série climatique est vide.")

    # Vérifier l'unicité de code_insee
    codes = set()
    for ligne in serie:
        code = ligne.get("code_insee")
        if code:
            codes.add(code)
    if len(codes) > 1:
        return _erreur("SERIE_INVALIDE", "La série contient plusieurs communes.")

    code_insee = codes.pop() if codes else ""

    # Vérifier les dates dupliquées
    dates_vues = set()
    for ligne in serie:
        date_str = ligne.get("date", "")
        if date_str in dates_vues:
            return _erreur("SERIE_INVALIDE", "La série contient des dates en double.")
        dates_vues.add(date_str)

    # Filtrer par période de l'horizon
    if horizon not in HORIZON_PERIODE:
        return _erreur("HORIZON_INCONNU", f"Horizon '{horizon}' non reconnu.")

    annee_debut, annee_fin = HORIZON_PERIODE[horizon]
    serie_filtree = []
    for ligne in serie:
        try:
            d = date.fromisoformat(ligne["date"])
        except (ValueError, KeyError):
            continue
        if annee_debut <= d.year <= annee_fin:
            serie_filtree.append(ligne)

    if not serie_filtree:
        return _erreur("SERIE_VIDE", "Aucune donnée dans la période de l'horizon.")

    return serie_filtree, code_insee


def calculer_indicateur(serie: list, id_culture: str, indicateur: str,
                        horizon: str, modele: str, identite: dict) -> dict:
    """
    Fonction principale de calcul des indicateurs climatiques.

    Conforme au contrat d'interface DEV ↔ DATA (partie C).

    :param serie: Série climatique (partie A)
    :param id_culture: Identifiant de la culture (ex: "vigne")
    :param indicateur: Nom de l'indicateur (ex: "jours_gel")
    :param horizon: Horizon temporel (ex: "2050")
    :param modele: Modèle climatique utilisé
    :param identite: Identité de l'utilisateur {"id_session": ..., "id_utilisateur": ...}
    :return: Dictionnaire résultat (partie B) ou erreur (partie D)
    """
    # Validation de l'identité
    if not identite or not identite.get("id_session"):
        return _erreur("IDENTITE_MANQUANTE", "L'identifiant de session est manquant.")

    # Validation de l'indicateur
    if indicateur not in INDICATEURS:
        return _erreur("INDICATEUR_INCONNU", f"L'indicateur '{indicateur}' n'est pas reconnu.")

    # Validation de l'horizon
    if horizon not in HORIZON_PERIODE:
        return _erreur("HORIZON_INCONNU", f"L'horizon '{horizon}' n'est pas reconnu.")

    # Lecture de la culture
    culture = _lire_culture(id_culture)
    if not culture:
        return _erreur("CULTURE_INCONNUE", f"La culture '{id_culture}' n'existe pas dans Dim_Culture.")

    # Validation de la série
    validation = _valider_serie(serie, horizon)
    if isinstance(validation, dict) and "erreur" in validation:
        return validation

    serie_filtree, code_insee = validation

    # Lecture de la commune
    commune = _lire_commune(code_insee)
    if not commune:
        return _erreur("COMMUNE_INCONNUE", f"La commune '{code_insee}' n'existe pas dans Dim_Commune.")

    latitude = commune["latitude"]
    annee_debut, annee_fin = HORIZON_PERIODE[horizon]
    periode = f"{annee_debut}-{annee_fin}"

    # Cas spécial : viabilité (combine les 4 indicateurs)
    if indicateur == "viabilite":
        return _calculer_viabilite(serie_filtree, code_insee, culture, latitude,
                                   id_culture, horizon, modele, identite, periode)

    # Calcul selon l'indicateur
    if indicateur == "jours_gel":
        annees, nb_jours_ignores = _calculer_jours_gel(serie_filtree, culture["seuil_gel_c"])
        valeur, nb_annees, nb_jours_ignores = _moyenne_annuelle(annees)
        if nb_annees == 0:
            return _erreur("SERIE_VIDE", "Aucune donnée valide dans la fenêtre de croissance.")
        # Vérifier le seuil des 50%
        total_jours_fenetre = nb_annees * 214  # ~214 jours dans la fenêtre
        if nb_jours_ignores > total_jours_fenetre * 0.5:
            return _erreur("DONNEES_INSUFFISANTES", "Plus de 50% des jours sont inutilisables.")
        verdict = _verdict_jours_gel(valeur)
        return {
            "id_session": identite["id_session"],
            "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee,
            "id_culture": id_culture,
            "horizon": horizon,
            "modele": modele,
            "periode": periode,
            "indicateur": indicateur,
            "valeur": round(valeur, 2),
            "unite": "jours",
            "verdict": verdict,
            "nb_annees": nb_annees,
            "nb_jours_ignores": nb_jours_ignores,
        }

    elif indicateur == "gdd":
        annees, nb_jours_ignores = _calculer_gdd(
            serie_filtree, culture["t_base_c"], culture["plafond_gdd_c"]
        )
        valeur, nb_annees, nb_jours_ignores = _moyenne_annuelle(annees)
        if nb_annees == 0:
            return _erreur("SERIE_VIDE", "Aucune donnée valide dans la fenêtre de croissance.")
        total_jours_fenetre = nb_annees * 214
        if nb_jours_ignores > total_jours_fenetre * 0.5:
            return _erreur("DONNEES_INSUFFISANTES", "Plus de 50% des jours sont inutilisables.")
        verdict = _verdict_gdd(valeur, culture["gdd_maturite_cj"])
        return {
            "id_session": identite["id_session"],
            "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee,
            "id_culture": id_culture,
            "horizon": horizon,
            "modele": modele,
            "periode": periode,
            "indicateur": indicateur,
            "valeur": round(valeur, 2),
            "unite": "°C·j",
            "verdict": verdict,
            "nb_annees": nb_annees,
            "nb_jours_ignores": nb_jours_ignores,
        }

    elif indicateur == "stress_thermique":
        annees, nb_jours_ignores = _calculer_stress_thermique(
            serie_filtree, culture["seuil_stress_thermique_c"]
        )
        valeur, nb_annees, nb_jours_ignores = _moyenne_annuelle(annees)
        if nb_annees == 0:
            return _erreur("SERIE_VIDE", "Aucune donnée valide dans la fenêtre de croissance.")
        total_jours_fenetre = nb_annees * 214
        if nb_jours_ignores > total_jours_fenetre * 0.5:
            return _erreur("DONNEES_INSUFFISANTES", "Plus de 50% des jours sont inutilisables.")
        verdict = _verdict_stress_thermique(valeur)
        return {
            "id_session": identite["id_session"],
            "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee,
            "id_culture": id_culture,
            "horizon": horizon,
            "modele": modele,
            "periode": periode,
            "indicateur": indicateur,
            "valeur": round(valeur, 2),
            "unite": "jours",
            "verdict": verdict,
            "nb_annees": nb_annees,
            "nb_jours_ignores": nb_jours_ignores,
        }

    elif indicateur == "bilan_hydrique":
        annees, nb_jours_ignores = _calculer_bilan_hydrique(serie_filtree, latitude)
        valeur, nb_annees, nb_jours_ignores = _moyenne_annuelle(annees)
        if nb_annees == 0:
            return _erreur("SERIE_VIDE", "Aucune donnée valide dans la fenêtre de croissance.")
        total_jours_fenetre = nb_annees * 214
        if nb_jours_ignores > total_jours_fenetre * 0.5:
            return _erreur("DONNEES_INSUFFISANTES", "Plus de 50% des jours sont inutilisables.")
        verdict = _verdict_bilan_hydrique(valeur, culture["besoin_eau_mm"])
        return {
            "id_session": identite["id_session"],
            "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee,
            "id_culture": id_culture,
            "horizon": horizon,
            "modele": modele,
            "periode": periode,
            "indicateur": indicateur,
            "valeur": round(valeur, 2),
            "unite": "mm",
            "verdict": verdict,
            "nb_annees": nb_annees,
            "nb_jours_ignores": nb_jours_ignores,
        }

    return _erreur("INDICATEUR_INCONNU", f"L'indicateur '{indicateur}' n'est pas implémenté.")


def _calculer_viabilite(serie: list, code_insee: str, culture: dict, latitude: float,
                        id_culture: str, horizon: str, modele: str, identite: dict,
                        periode: str) -> dict:
    """
    Calcule la viabilité en combinant les 4 indicateurs.
    Retourne le pire verdict (partie C).
    """
    verdicts = []
    max_jours_ignores = 0

    # Jours de gel
    annees_gel, ignores_gel = _calculer_jours_gel(serie, culture["seuil_gel_c"])
    val_gel, _, _ = _moyenne_annuelle(annees_gel)
    if val_gel is not None:
        verdicts.append(_verdict_jours_gel(val_gel))
    max_jours_ignores = max(max_jours_ignores, ignores_gel)

    # GDD
    annees_gdd, ignores_gdd = _calculer_gdd(serie, culture["t_base_c"], culture["plafond_gdd_c"])
    val_gdd, _, _ = _moyenne_annuelle(annees_gdd)
    if val_gdd is not None:
        v = _verdict_gdd(val_gdd, culture["gdd_maturite_cj"])
        if v is not None:
            verdicts.append(v)
    max_jours_ignores = max(max_jours_ignores, ignores_gdd)

    # Stress thermique
    annees_stress, ignores_stress = _calculer_stress_thermique(
        serie, culture["seuil_stress_thermique_c"]
    )
    val_stress, _, _ = _moyenne_annuelle(annees_stress)
    if val_stress is not None:
        verdicts.append(_verdict_stress_thermique(val_stress))
    max_jours_ignores = max(max_jours_ignores, ignores_stress)

    # Bilan hydrique
    annees_bilan, ignores_bilan = _calculer_bilan_hydrique(serie, latitude)
    val_bilan, _, _ = _moyenne_annuelle(annees_bilan)
    if val_bilan is not None:
        verdicts.append(_verdict_bilan_hydrique(val_bilan, culture["besoin_eau_mm"]))
    max_jours_ignores = max(max_jours_ignores, ignores_bilan)

    if not verdicts:
        return _erreur("SERIE_VIDE", "Aucune donnée valide pour calculer la viabilité.")

    pire = _pire_verdict(verdicts)

    return {
        "id_session": identite["id_session"],
        "id_utilisateur": identite.get("id_utilisateur"),
        "code_insee": code_insee,
        "id_culture": id_culture,
        "horizon": horizon,
        "modele": modele,
        "periode": periode,
        "indicateur": "viabilite",
        "valeur": None,
        "unite": None,
        "verdict": pire,
        "nb_annees": 1,
        "nb_jours_ignores": max_jours_ignores,
    }
