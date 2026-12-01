from flask import Blueprint, render_template

bp_connexion = Blueprint("connexion", __name__)


@bp_connexion.route("/connexion")
def index():
    return render_template("connexion.html")