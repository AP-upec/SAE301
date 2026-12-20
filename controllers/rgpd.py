"""Page « Mes données » : voir ce qui est enregistré et exercer son droit à l'effacement (RGPD)."""
import logging

from flask import Blueprint, render_template, request, session

from data.acces_base import connecter
from models.identite import obtenir_id_session
from models.rgpd import EffacementBase

bp_rgpd = Blueprint("rgpd", __name__)
logger = logging.getLogger(__name__)

MESSAGE_SERVICE = "Le service est momentanément indisponible. Veuillez réessayer plus tard."
MESSAGE_CONFIRMATION = "Cochez la case de confirmation pour continuer."


def utiliser_base(action):
    """Ouvre une connexion à la base, exécute action(effacement), puis referme toujours la connexion."""
    connexion = connecter()
    try:
        return action(EffacementBase(connexion))
    finally:
        connexion.close()


def afficher(message=None, erreur=None, code_http=200):
    """Affiche la page avec le nombre de résultats du visiteur (None si la base ne répond pas)."""
    try:
        nb_resultats = utiliser_base(lambda b: b.compter_resultats_session(obtenir_id_session()))
    except Exception:
        logger.exception("Lecture du nombre de résultats impossible")
        nb_resultats = None
    return render_template("mes_donnees.html", nb_resultats=nb_resultats, message=message, erreur=erreur,
                           connecte="id_utilisateur" in session), code_http


@bp_rgpd.route("/mes-donnees")
def index():
    return afficher()


@bp_rgpd.route("/mes-donnees/effacer", methods=["POST"])
def effacer_resultats():
    if request.form.get("confirmation") != "oui":
        return afficher(erreur=MESSAGE_CONFIRMATION, code_http=400)
    try:
        nb = utiliser_base(lambda b: b.effacer_resultats_session(obtenir_id_session()))
    except Exception:
        logger.exception("Effacement des résultats impossible")
        return afficher(erreur=MESSAGE_SERVICE, code_http=503)
    session.pop("id_session", None)          # nouvel identifiant : plus aucun lien avec les anciens résultats
    return afficher(message=f"Vos résultats ont été effacés ({nb} ligne(s)). Un nouvel identifiant vous a été attribué.")


@bp_rgpd.route("/compte/supprimer", methods=["POST"])
def supprimer_compte():
    id_utilisateur = session.get("id_utilisateur")
    if not id_utilisateur:
        return afficher(erreur="Vous devez être connecté(e) pour supprimer votre compte.", code_http=401)
    if request.form.get("confirmation") != "oui":
        return afficher(erreur=MESSAGE_CONFIRMATION, code_http=400)
    try:
        nb = utiliser_base(lambda b: b.supprimer_compte(id_utilisateur))
    except Exception:
        logger.exception("Suppression du compte impossible")
        return afficher(erreur=MESSAGE_SERVICE, code_http=503)
    session.clear()                          # déconnexion et nouvel identifiant de session
    return afficher(message=f"Votre compte et ses résultats ({nb} ligne(s)) ont été supprimés.")
