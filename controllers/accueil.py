from flask import Blueprint, render_template

bp_accueil = Blueprint("accueil", __name__)


@bp_accueil.route("/")
def index():
    """Page d'accueil : présentation du site, des modules et des publics visés."""
    return render_template("accueil.html")