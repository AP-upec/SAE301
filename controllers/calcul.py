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
    if "id_session" not in flask_session:
        flask_session["id_session"] = str(uuid.uuid4())
    return flask_session["id_session"]


def _lire_cultures() -> list:
    """Récupère la liste des cultures depuis Dim_Culture."""
    db_session = Session()
    try:
        stmt = text("SELECT id_culture, libelle FROM Dim_Culture ORDER BY libelle")
        rows = db_session.execute(stmt).fetchall()
        return [{"id_culture": r[0], "libelle": r[1]} for r in rows]
    finally:
        db_session.close()


def _lire_communes() -> list:
    """Récupère la liste des communes depuis Dim_Commune."""
    db_session = Session()
    try:
        stmt = text("SELECT code_insee, nom, latitude FROM Dim_Commune ORDER BY nom")
        rows = db_session.execute(stmt).fetchall()
        return [{"code_insee": r[0], "nom": r[1], "latitude": r[2]} for r in rows]
    finally:
        db_session.close()


@bp_calcul.route("/calcul")
def page_calcul():
    """Page principale de calcul des indicateurs."""
    cultures = _lire_cultures()
    communes = _lire_communes()
    modeles = get_modeles()
    id_session = _get_id_session()

    # Récupérer les résultats déjà calculés pour cette session
    resultats = get_resultats_session(id_session)

    return render_template(
        "calcul.html",
        cultures=cultures,
        communes=communes,
        modeles=modeles,
        horizons=list(HORIZON_PERIODE.keys()),
        indicateurs=list(INDICATEURS),
        resultats=resultats,
        id_session=id_session,
    )


@bp_calcul.route("/api/calculer", methods=["POST"])
def api_calculer():
    """
    Endpoint API pour calculer un indicateur.

    Body JSON attendu :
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

    # Récupérer la latitude de la commune
    db_session = Session()
    try:
        stmt = text("SELECT latitude FROM Dim_Commune WHERE code_insee = :code")
        row = db_session.execute(stmt, {"code": code_insee}).first()
        if not row:
            return jsonify({"erreur": "COMMUNE_INCONNUE", "message": f"Commune '{code_insee}' introuvable."}), 404
        latitude = row[0]
    finally:
        db_session.close()

    # Longitude par défaut (à affiner si disponible dans Dim_Commune)
    longitude = 2.5479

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
    enregistrer_resultat(resultat)

    return jsonify(resultat), 200


@bp_calcul.route("/api/resultats", methods=["GET"])
def api_resultats():
    """Récupère les résultats d'une session."""
    id_session = _get_id_session()
    resultats = get_resultats_session(id_session)
    return jsonify(resultats), 200


@bp_calcul.route("/api/effacer", methods=["POST"])
def api_effacer():
    """Efface les données d'une session (conformité RGPD)."""
    id_session = _get_id_session()
    ok = effacer_par_session(id_session)
    if ok:
        return jsonify({"statut": "ok", "message": "Données effacées."}), 200
    return jsonify({"erreur": "ECHEC", "message": "Échec de l'effacement."}), 500
