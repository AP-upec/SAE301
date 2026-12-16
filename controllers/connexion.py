from flask import Blueprint, render_template, request

bp_connexion = Blueprint("connexion", __name__)


@bp_connexion.route("/connexion", methods=["GET", "POST"])
def index():
    erreur = None
    message = None
    email = ""
    code_http = 200
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")
        if not email or not mot_de_passe:
            erreur = "Renseignez votre adresse e-mail et votre mot de passe."
            code_http = 400
        else:
            message = "La connexion aux comptes n'est pas encore activée sur cette version du site."
    return render_template("connexion.html", erreur=erreur, message=message, email=email), code_http


@bp_connexion.route("/inscription", methods=["GET", "POST"])
def inscription():
    erreur = None
    message = None
    email = ""
    code_http = 200
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        mot_de_passe = request.form.get("mot_de_passe", "")
        consentement = request.form.get("consentement")
        if not email or "@" not in email or not mot_de_passe:
            erreur = "Renseignez une adresse e-mail valide et un mot de passe."
            code_http = 400
        elif consentement != "oui":
            erreur = "Votre consentement à la politique de confidentialité est nécessaire."
            code_http = 400
        else:
            message = "La création de compte n'est pas encore activée sur cette version du site."
    return render_template(
        "inscription.html", erreur=erreur, message=message, email=email
    ), code_http