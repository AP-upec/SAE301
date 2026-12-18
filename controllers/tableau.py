import csv
import io

from flask import Blueprint, Response, current_app, render_template, request

from models.fact_indicateur import lire_resultats_session
from models.identite import obtenir_id_session

bp_tableau = Blueprint("tableau", __name__)

HORIZONS = [
    ("reference", "Référence (1991–2020)"),
    ("2030", "2030 (2021–2030)"),
    ("2040", "2040 (2031–2040)"),
    ("2050", "2050 (2041–2050)"),
]
LIBELLES_INDICATEURS = {
    "jours_gel": "Jours de gel",
    "gdd": "Degrés-jours de croissance (GDD)",
    "stress_thermique": "Jours de stress thermique",
    "bilan_hydrique": "Bilan hydrique",
    "viabilite": "Viabilité",
}
LIBELLES_VERDICTS = {
    "viable": "Viable",
    "a_risque": "À risque",
    "non_viable": "Non viable",
}
TAILLE_PAGE = 20


def _preparer_resultats(resultats):
    """Recherche dans les informations affichées et enregistrées pour la session."""
    recherche = request.args.get("q", "").strip()[:100]

    filtres = resultats
    if recherche:
        terme = recherche.casefold()
        filtres = [
            ligne for ligne in filtres
            if any(
                terme in str(valeur or "").casefold()
                for valeur in (
                    ligne.get("horizon"),
                    dict(HORIZONS).get(ligne.get("horizon"), ligne.get("horizon")),
                    ligne.get("nom_commune"),
                    ligne.get("nom_culture"),
                    ligne.get("nom_modele"),
                    ligne.get("indicateur"),
                    LIBELLES_INDICATEURS.get(
                        ligne.get("indicateur"), ligne.get("indicateur")
                    ),
                    ligne.get("valeur"),
                    ligne.get("unite"),
                    ligne.get("verdict"),
                    LIBELLES_VERDICTS.get(ligne.get("verdict"), ligne.get("verdict")),
                )
            )
        ]

    return {
        "libelles_horizons": dict(HORIZONS),
        "recherche": recherche,
        "resultats_filtres": filtres,
    }


def _charger_resultats():
    return lire_resultats_session(obtenir_id_session())


def _contexte_indisponible():
    return {
        "libelles_horizons": dict(HORIZONS),
        "recherche": "",
        "lignes": [],
        "nombre_resultats": 0,
        "nombre_total": 0,
        "page": 1,
        "nombre_pages": 1,
        "erreur": "L'historique est momentanément indisponible. Veuillez réessayer plus tard.",
        "libelles_indicateurs": LIBELLES_INDICATEURS,
        "libelles_verdicts": LIBELLES_VERDICTS,
    }


def _afficher_erreur_base():
    current_app.logger.exception("Lecture de l'historique de session impossible")
    reponse = current_app.make_response(
        (render_template("tableau.html", **_contexte_indisponible()), 503)
    )
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@bp_tableau.route("/tableau")
def index():
    try:
        resultats = _charger_resultats()
    except Exception:
        return _afficher_erreur_base()

    contexte = _preparer_resultats(resultats)
    nombre_total = len(contexte["resultats_filtres"])
    nombre_pages = max(1, (nombre_total + TAILLE_PAGE - 1) // TAILLE_PAGE)
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    page = min(page, nombre_pages)
    debut = (page - 1) * TAILLE_PAGE

    reponse = current_app.make_response(render_template(
        "tableau.html",
        **{
            **contexte,
            "lignes": contexte["resultats_filtres"][debut:debut + TAILLE_PAGE],
            "nombre_resultats": len(resultats),
            "nombre_total": nombre_total,
            "page": page,
            "nombre_pages": nombre_pages,
            "erreur": None,
            "libelles_indicateurs": LIBELLES_INDICATEURS,
            "libelles_verdicts": LIBELLES_VERDICTS,
        },
    ))
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


def _cellule_csv(valeur):
    """Neutralise les cellules textuelles qui seraient interprétées comme une formule."""
    if valeur is None:
        return ""
    if isinstance(valeur, (int, float)):
        return valeur
    texte = str(valeur)
    if texte.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + texte
    return texte


@bp_tableau.route("/tableau/export.csv")
def export_csv():
    try:
        resultats = _charger_resultats()
    except Exception:
        return _afficher_erreur_base()

    contexte = _preparer_resultats(resultats)
    sortie = io.StringIO(newline="")
    sortie.write("\ufeff")
    writer = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    writer.writerow([
        "Horizon", "Commune", "Culture", "Modèle climatique", "Indicateur",
        "Valeur", "Unité", "Verdict",
    ])
    for ligne in contexte["resultats_filtres"]:
        writer.writerow([
            _cellule_csv(ligne.get("horizon")),
            _cellule_csv(ligne.get("nom_commune")),
            _cellule_csv(ligne.get("nom_culture")),
            _cellule_csv(ligne.get("nom_modele")),
            _cellule_csv(LIBELLES_INDICATEURS.get(ligne.get("indicateur"), ligne.get("indicateur"))),
            _cellule_csv(ligne.get("valeur")),
            _cellule_csv(ligne.get("unite")),
            _cellule_csv(LIBELLES_VERDICTS.get(ligne.get("verdict"), ligne.get("verdict"))),
        ])

    reponse = Response(sortie.getvalue(), content_type="text/csv; charset=utf-8")
    reponse.headers["Content-Disposition"] = 'attachment; filename="climature-resultats.csv"'
    reponse.headers["Cache-Control"] = "no-store"
    return reponse