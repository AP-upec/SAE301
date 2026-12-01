from flask import Blueprint, render_template

bp_carte = Blueprint("carte", __name__)


@bp_carte.route("/carte")
def index():
    return render_template("carte.html")