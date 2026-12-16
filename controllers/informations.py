from flask import Blueprint, render_template


bp_informations = Blueprint("informations", __name__)


@bp_informations.route("/confidentialite")
def confidentialite():
    return render_template("confidentialite.html")


@bp_informations.route("/mentions-legales")
def mentions_legales():
    return render_template("mentions_legales.html")