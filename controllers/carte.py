from flask import Blueprint, current_app, render_template, request, session
from flask import Blueprint, current_app, render_template, request
from sqlalchemy.exc import SQLAlchemyError

from data.chaine import calculer_et_enregistrer
from models.client_api import ClientAPIErreur, obtenir_serie
from models.identite import obtenir_id_session
from models.referentiels import lister_communes, lister_cultures

bp_carte = Blueprint("carte", __name__)

# Horizons du contrat d'interface (partie C) : (valeur envoyée, texte affiché)
HORIZONS = [
    ("reference", "Référence (1991-2020)"),
    ("2030", "2030 (2021-2030)"),
    ("2040", "2040 (2031-2040)"),
    ("2050", "2050 (2041-2050)"),
]

# Modèle climatique utilisé pour le MVP (recommandé par le sujet : le plus complet)
MODELE = "MRI_AGCM3_2_S"

# Textes affichés pour chaque indicateur et chaque verdict
LIBELLES_INDICATEURS = {
    "jours_gel": "Jours de gel",
    "gdd": "Degrés-jours de croissance (GDD)",
    "stress_thermique": "Jours de stress thermique",
    "bilan_hydrique": "Bilan hydrique (pluie − évapotranspiration)",
}
LIBELLES_VERDICTS = {"viable": "Viable", "a_risque": "À risque", "non_viable": "Non viable"}

# Codes d'erreur du module de DATA (partie D du contrat) -> message pour l'utilisateur
MESSAGES_ERREURS_DATA = {
    "CULTURE_INCONNUE": "La culture choisie n'est pas disponible.",
    "MODELE_INCONNU": "Le modèle climatique n'est pas disponible.",
    "COMMUNE_INCONNUE": "La commune choisie n'est pas disponible.",
    "SERIE_VIDE": "Données climatiques indisponibles pour cette sélection.",
    "DONNEES_INSUFFISANTES": "Attention : trop de données climatiques manquantes pour un calcul fiable.",
}
MESSAGE_ERREUR_INTERNE = "Une erreur interne est survenue. Veuillez réessayer plus tard."
MESSAGE_SERVICE_INDISPONIBLE = "Le service est momentanément indisponible. Veuillez réessayer plus tard."


def verifier_choix(choix, communes, cultures):
    """Vérifie les choix reçus dans l'adresse.
    Renvoie None si tout est valide, sinon un message d'erreur à afficher."""
    codes_communes = {code for code, nom in communes}
    codes_cultures = {code for code, nom in cultures}
    codes_horizons = {code for code, texte in HORIZONS}

    if choix["code_insee"] not in codes_communes:
        return "La commune choisie n'est pas disponible."
    if choix["culture"] not in codes_cultures:
        return "La culture choisie n'est pas disponible."
    if choix["horizon"] not in codes_horizons:
        return "L'horizon choisi n'est pas disponible."
    return None


def calculer_pour(choix):
    """Parcours complet : série Open-Meteo -> chaîne DATA (calcul + enregistrement).
    Renvoie (liste_de_resultats, None) ou (None, message_d_erreur)."""
    # 1. La série climatique (client API + cache)
    try:
        serie = obtenir_serie(choix["code_insee"], MODELE, choix["horizon"])
    except ClientAPIErreur as erreur:
        current_app.logger.warning("Client API : %s", erreur)
        return None, erreur.message          # DATA n'est PAS appelé (contrat, partie D)

    # 2. La chaîne de DATA : calcule les 5 indicateurs ET les enregistre dans Fact_Indicateur
    try:
        resultats = calculer_et_enregistrer(
            serie, choix["culture"], choix["horizon"], MODELE, obtenir_id_session(),
            id_utilisateur=session.get("id_utilisateur"))
    except Exception:
        # base indisponible, enregistrement impossible... : le détail va dans les logs
        current_app.logger.exception("Calcul ou enregistrement impossible")
        return None, MESSAGE_SERVICE_INDISPONIBLE

    # 3. Un résultat peut être un objet d'erreur (partie D du contrat)
    erreurs = [r for r in resultats.values() if "erreur" in r]
    if erreurs:
        current_app.logger.error("Erreur DATA : %s", erreurs[0])
        return None, MESSAGES_ERREURS_DATA.get(erreurs[0]["erreur"], MESSAGE_ERREUR_INTERNE)

    return list(resultats.values()), None


@bp_carte.route("/carte")
def index():
    # 1. Les listes de choix viennent de la base
    try:
        communes = lister_communes()
        cultures = lister_cultures()
    except SQLAlchemyError:
        current_app.logger.exception("Lecture des référentiels impossible")
        return render_template(
            "carte.html", communes=[], cultures=[], horizons=HORIZONS, choix={},
            erreur=MESSAGE_SERVICE_INDISPONIBLE, resultats=None, modele=MODELE,
            libelles_indicateurs=LIBELLES_INDICATEURS, libelles_verdicts=LIBELLES_VERDICTS,
        ), 503

    # 2. Les choix de l'utilisateur, lus dans l'adresse
    choix = {
        "code_insee": request.args.get("code_insee", ""),
        "culture": request.args.get("culture", ""),
        "horizon": request.args.get("horizon", ""),
    }

    # 3. Si le formulaire a été envoyé : vérification, puis calcul
    erreur = None
    resultats = None
    code_http = 200
    if any(choix.values()):
        erreur = verifier_choix(choix, communes, cultures)
        if erreur is not None:
            code_http = 400                     # demande invalide
        else:
            resultats, erreur = calculer_pour(choix)

    return render_template(
        "carte.html", communes=communes, cultures=cultures, horizons=HORIZONS,
        choix=choix, erreur=erreur, resultats=resultats, modele=MODELE,
        libelles_indicateurs=LIBELLES_INDICATEURS, libelles_verdicts=LIBELLES_VERDICTS,
    ), code_http