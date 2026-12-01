"""
Contrôleur pour le calcul des indicateurs climatiques.

Orchestre le flux : API Open-Meteo → calcul → persistance → affichage.
"""

import uuid
from flask import Blueprint, render_template, request, jsonify, session as flask_session
from sqlalchemy import text
from models.db import Session
from models.calcul import calculer_indicateur, HORIZON_PERIODE, INDICATEURS
from models.meteo import fetch_climate_data, get_modeles
from models.fact_indicateur import enregistrer_resultat, effacer_par_session, get_resultats_session

bp_calcul = Blueprint("calcul", __name__)


def _get_id_session() -> str:
    """Obtient ou crée un identifiant de session anonyme."""
    try:
        id_session = uuid.UUID(flask_session.get("id_session")).hex
    except (AttributeError, TypeError, ValueError):
        id_session = uuid.uuid4().hex
    flask_session["id_session"] = id_session
    return id_session


# Données par défaut quand la base n'est pas disponible
CULTURES_PAR_DEFAUT = [
    {"id_culture": "vigne", "libelle": "Vigne"},
    {"id_culture": "mais_grain", "libelle": "Maïs grain"},
    {"id_culture": "tournesol", "libelle": "Tournesol"},
    {"id_culture": "ble_tendre", "libelle": "Blé tendre"},
]

COMMUNES_PAR_DEFAUT = [
    {"code_insee": "51454", "nom": "Reims", "latitude": 49.2583, "longitude": 4.0317},
    {"code_insee": "75056", "nom": "Paris", "latitude": 48.8566, "longitude": 2.3522},
    {"code_insee": "69123", "nom": "Lyon", "latitude": 45.7640, "longitude": 4.8357},
    {"code_insee": "33063", "nom": "Bordeaux", "latitude": 44.8378, "longitude": -0.5792},
    {"code_insee": "13055", "nom": "Marseille", "latitude": 43.2965, "longitude": 5.3698},
    {"code_insee": "34172", "nom": "Montpellier", "latitude": 43.6108, "longitude": 3.8767},
]


def _lire_cultures() -> list:
    db_session = Session()
    try:
        stmt = text("SELECT id_culture, nom_culture FROM Dim_Culture ORDER BY nom_culture")
        rows = db_session.execute(stmt).fetchall()
        return [{"id_culture": r[0], "libelle": r[1]} for r in rows]
    except Exception:
        return CULTURES_PAR_DEFAUT.copy()
    finally:
        db_session.close()


def _lire_communes() -> list:
    db_session = Session()
    try:
        stmt = text(
            "SELECT code_insee, nom_commune, latitude, longitude "
            "FROM Dim_Commune ORDER BY nom_commune"
        )
        rows = db_session.execute(stmt).fetchall()
        return [
            {"code_insee": r[0], "nom": r[1], "latitude": r[2], "longitude": r[3]}
            for r in rows
        ]
    except Exception:
        return COMMUNES_PAR_DEFAUT.copy()
    finally:
        db_session.close()


def _lire_modeles() -> list:
    db_session = Session()
    try:
        stmt = text("SELECT nom_modele FROM Dim_Modele ORDER BY nom_modele")
        rows = db_session.execute(stmt).fetchall()
        return [r[0] for r in rows] or get_modeles()
    except Exception:
        return get_modeles()
    finally:
        db_session.close()


@bp_calcul.route("/calcul")
def page_calcul():
    """Page principale de calcul des indicateurs."""
    cultures = _lire_cultures()
    communes = _lire_communes()
    modeles = _lire_modeles()
    id_session = _get_id_session()
    historique_disponible = True

    try:
        resultats = get_resultats_session(id_session)
    except Exception:
        resultats = []
        historique_disponible = False

    return render_template(
        "calcul.html",
        cultures=cultures,
        communes=communes,
        modeles=modeles,
        horizons=list(HORIZON_PERIODE.keys()),
        indicateurs=list(INDICATEURS),
        resultats=resultats,
        id_session=id_session,
        historique_disponible=historique_disponible,
    )


@bp_calcul.route("/api/calculer", methods=["POST"])
def api_calculer():
    """
    Endpoint API pour calculer un indicateur.

    Body JSON attendu, ex :
    {
        "code_insee": "51454",
        "id_culture": "vigne",
        "indicateur": "jours_gel",
        "horizon": "2050",
        "modele": "MRI_AGCM3_2_S"
    }
    """
    data = request.get_json()
    if not data:
        return jsonify({"erreur": "REQUETE_INVALIDE", "message": "Body JSON requis."}), 400

    code_insee = data.get("code_insee", "")
    id_culture = data.get("id_culture", "")
    indicateur = data.get("indicateur", "")
    horizon = data.get("horizon", "")
    modele = data.get("modele", "")

    id_session = _get_id_session()

    # Récupérer la latitude et longitude de la commune
    # D'abord essayer la base, puis les données par défaut
    latitude = None
    longitude = None
    db_session = Session()
    try:
        stmt = text(
            "SELECT latitude, longitude FROM Dim_Commune WHERE code_insee = :code"
        )
        row = db_session.execute(stmt, {"code": code_insee}).first()
        if row:
            latitude = row[0]
            longitude = row[1]
    except Exception:
        pass
    finally:
        db_session.close()

    # Si pas trouvé en base, chercher dans les données par défaut
    if latitude is None:
        for comm in COMMUNES_PAR_DEFAUT:
            if comm["code_insee"] == code_insee:
                latitude = comm["latitude"]
                longitude = comm["longitude"]
                break

    if latitude is None:
        return jsonify({"erreur": "COMMUNE_INCONNUE", "message": f"Commune '{code_insee}' introuvable."}), 404

    # Récupérer la période de l'horizon
    if horizon not in HORIZON_PERIODE:
        return jsonify({"erreur": "HORIZON_INCONNU", "message": f"Horizon '{horizon}' non reconnu."}), 400

    annee_debut, annee_fin = HORIZON_PERIODE[horizon]
    from datetime import date
    start_date = date(annee_debut, 1, 1)
    end_date = date(annee_fin, 12, 31)

    # Récupérer les données climatiques depuis Open-Meteo
    serie = fetch_climate_data(code_insee, latitude, longitude, start_date, end_date, modele)
    if serie is None:
        return jsonify({"erreur": "API_ERREUR", "message": "Données climatiques indisponibles."}), 503

    # Préparer l'identité
    identite = {
        "id_session": id_session,
        "id_utilisateur": flask_session.get("id_utilisateur"),
    }

    # Calculer l'indicateur
    resultat = calculer_indicateur(serie, id_culture, indicateur, horizon, modele, identite)

    # Si c'est une erreur, la retourner
    if "erreur" in resultat:
        code = 400
        if resultat["erreur"] in ("SERIE_VIDE", "DONNEES_INSUFFISANTES"):
            code = 422
        return jsonify(resultat), code

    # Enregistrer le résultat
    resultat["enregistre_en_base"] = enregistrer_resultat(resultat)

    return jsonify(resultat), 200


@bp_calcul.route("/api/resultats", methods=["GET"])
def api_resultats():
    """Récupère les résultats d'une session."""
    id_session = _get_id_session()
    try:
        resultats = get_resultats_session(id_session)
    except Exception:
        return jsonify({
            "erreur": "BASE_INDISPONIBLE",
            "message": "Impossible de charger l'historique depuis la base de données.",
        }), 503
    return jsonify(resultats), 200


@bp_calcul.route("/api/effacer", methods=["POST"])
def api_effacer():
    """Efface les données d'une session (conformité RGPD)."""
    id_session = _get_id_session()
    ok = effacer_par_session(id_session)
    if ok:
        return jsonify({"statut": "ok", "message": "Données effacées."}), 200
    return jsonify({"erreur": "ECHEC", "message": "Échec de l'effacement."}), 500
