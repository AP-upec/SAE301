from flask import Blueprint, render_template

bp_tableau = Blueprint("tableau", __name__)


@bp_tableau.route("/tableau")
def index():
    return render_template("tableau.html")