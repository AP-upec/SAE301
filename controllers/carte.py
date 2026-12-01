from flask import Blueprint, render_template, request
from sqlalchemy.exc import SQLAlchemyError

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


@bp_carte.route("/carte")
def index():
    # 1. Les listes de choix viennent de la base
    try:
        communes = lister_communes()
        cultures = lister_cultures()
    except SQLAlchemyError:
        return render_template(
            "carte.html", communes=[], cultures=[], horizons=HORIZONS, choix={},
            erreur="Le service est momentanément indisponible. Veuillez réessayer plus tard.",
            selection_valide=False, modele=MODELE,
        ), 503

    # 2. Les choix de l'utilisateur, lus dans l'adresse (?code_insee=...&culture=...&horizon=...)
    choix = {
        "code_insee": request.args.get("code_insee", ""),
        "culture": request.args.get("culture", ""),
        "horizon": request.args.get("horizon", ""),
    }

    # 3. Si l'utilisateur a envoyé le formulaire, on vérifie ses choix
    erreur = None
    selection_valide = False
    if any(choix.values()):
        erreur = verifier_choix(choix, communes, cultures)
        selection_valide = erreur is None

    # (Étape 9 : si selection_valide, on appellera le client API puis le calcul de DATA ici.)

    code_http = 400 if erreur else 200
    return render_template(
        "carte.html", communes=communes, cultures=cultures, horizons=HORIZONS,
        choix=choix, erreur=erreur, selection_valide=selection_valide, modele=MODELE,
    ), code_http