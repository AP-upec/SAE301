from flask import Blueprint, current_app, render_template, request

from data.acces_base import DimsBase, connecter
from data.donnees_carte import preparer_carte_avant_apres
from models.carte_france import dessiner_carte, regrouper_evolutions
from models.referentiels import lister_cultures

bp_en_2050 = Blueprint("en_2050", __name__)

CULTURE_PAR_DEFAUT = "vigne"
LIBELLES_VERDICTS = {"viable": "Viable", "a_risque": "À risque", "non_viable": "Non viable", "aucun": "Non calculé"}
MESSAGE_INDISPONIBLE = "Les cartes sont momentanément indisponibles. Veuillez réessayer plus tard."


def lire_points(code_culture):
    """Verdict de chaque commune en 1991-2020 et en 2041-2050, lu dans les résultats précalculés par DATA
    (le verdict d'une commune est le plus prudent des 2 modèles)."""
    connexion = connecter()
    try:
        return preparer_carte_avant_apres(DimsBase(connexion), code_culture, "reference", "2050")
    finally:
        connexion.close()


@bp_en_2050.route("/en-2050")
def index():
    culture = request.args.get("culture", CULTURE_PAR_DEFAUT)
    try:
        cultures = lister_cultures()
        if culture not in dict(cultures):
            return render_template("en_2050.html", cultures=cultures, choix=CULTURE_PAR_DEFAUT,
                                   erreur="Culture inconnue : choisissez-en une dans la liste."), 400
        points = lire_points(culture)
    except Exception:
        current_app.logger.exception("Page « Et en 2050 ? » indisponible")
        return render_template("en_2050.html", cultures=[], choix=culture, erreur=MESSAGE_INDISPONIBLE), 503

    return render_template(
        "en_2050.html", cultures=cultures, choix=culture, nom_culture=dict(cultures)[culture],
        carte_avant=dessiner_carte(points, "verdict_avant"), carte_apres=dessiner_carte(points, "verdict_apres"),
        groupes=regrouper_evolutions(points), libelles_verdicts=LIBELLES_VERDICTS,
    )
