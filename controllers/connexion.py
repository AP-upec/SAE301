import logging

from flask import Blueprint, redirect, render_template, request, session, url_for

from data.acces_base import connecter
from data.comptes import ComptesBase, CompteErreur

bp_connexion = Blueprint("connexion", __name__)
logger = logging.getLogger(__name__)

CLE_UTILISATEUR = "id_utilisateur"
MESSAGE_SERVICE = "Le service est momentanément indisponible. Veuillez réessayer plus tard."
MESSAGE_CONNEXION_REFUSEE = "E-mail ou mot de passe incorrect."


def utiliser_comptes(action):
    """Ouvre une connexion à la base, exécute action(comptes), puis referme toujours la connexion."""
    connexion = connecter()
    try:
        return action(ComptesBase(connexion))
    finally:
        connexion.close()


@bp_connexion.route("/connexion", methods=["GET", "POST"])
def index():
    erreur = None
    email = ""
    code_http = 200
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")
        if not email or not mot_de_passe:
            erreur = "Renseignez votre adresse e-mail et votre mot de passe."
            code_http = 400
        else:
            try:
                id_utilisateur = utiliser_comptes(lambda c: c.verifier_connexion(email, mot_de_passe))
            except Exception:
                logger.exception("Connexion impossible (base de données)")
                erreur, code_http = MESSAGE_SERVICE, 503
            else:
                if id_utilisateur is None:
                    erreur, code_http = MESSAGE_CONNEXION_REFUSEE, 401
                else:
                    session[CLE_UTILISATEUR] = id_utilisateur
                    return redirect(url_for("connexion.index"))
    return render_template(
        "connexion.html", erreur=erreur, email=email,
        connecte=CLE_UTILISATEUR in session,
    ), code_http


@bp_connexion.route("/inscription", methods=["GET", "POST"])
def inscription():
    erreur = None
    email = ""
    code_http = 200
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")
        consentement = request.form.get("consentement") == "oui"
        if not consentement:
            # Refusé tout de suite, sans ouvrir de connexion à la base
            erreur = "Il faut accepter la politique de confidentialité pour créer un compte."
            return render_template("inscription.html", erreur=erreur, email=email), 400
        try:
            id_utilisateur = utiliser_comptes(
                lambda c: c.creer_utilisateur(email, mot_de_passe, consentement))
        except CompteErreur as e:
            erreur, code_http = e.message, 400
        except Exception:
            logger.exception("Inscription impossible (base de données)")
            erreur, code_http = MESSAGE_SERVICE, 503
        else:
            session[CLE_UTILISATEUR] = id_utilisateur
            return redirect(url_for("connexion.index"))
    return render_template("inscription.html", erreur=erreur, email=email), code_http


@bp_connexion.route("/deconnexion", methods=["POST"])
def deconnexion():
    session.pop(CLE_UTILISATEUR, None)
    return redirect(url_for("accueil.index"))