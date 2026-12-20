from concurrent.futures import ThreadPoolExecutor
from flask import Blueprint, current_app, render_template, request, session
from sqlalchemy.exc import SQLAlchemyError
from data.acces_base import connecter
from data.calcul_indicateurs import FENETRES_PAR_CULTURE
from data.chaine import MODELES_RETENUS, calculer_et_enregistrer, calculer_fourchette
from data.courbes import preparer_courbes
from models.graphique import dessiner_courbe
from models.client_api import ClientAPIErreur, obtenir_serie
from models.identite import obtenir_id_session
from models.referentiels import lister_communes, lister_cultures

bp_carte = Blueprint("carte", __name__)

# Horizons du contrat d'interface (partie C) : (valeur envoyée, texte affiché)
HORIZONS = [
    ("reference", "Référence (1991-2020)"),
    ("2030", "2030 (2021-2030)"),
    ("2040", "2040 (2031-2040)"),
    ("2050", "2050 (2041-2050)"),
]

# Les 2 modèles climatiques du contrat v2 (décision 11) : leur écart donne la fourchette d'incertitude
MODELES = MODELES_RETENUS            # ("MRI_AGCM3_2_S", "CMCC_CM2_VHR4")

# Noms courts affichés dans le tableau (les noms complets restent dans la source, sous les résultats)
NOMS_COURTS_MODELES = {"MRI_AGCM3_2_S": "MRI", "CMCC_CM2_VHR4": "CMCC"}

# Textes affichés pour chaque indicateur et chaque verdict
LIBELLES_INDICATEURS = {
    "jours_gel": "Jours de gel",
    "gdd": "Degrés-jours de croissance (GDD)",
    "stress_thermique": "Jours de stress thermique",
    "bilan_hydrique": "Bilan hydrique (pluie − évapotranspiration)",
}
LIBELLES_VERDICTS = {"viable": "Viable", "a_risque": "À risque", "non_viable": "Non viable"}


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def _date_en_texte(mois_jour):
    """(5, 1) -> « 1er mai » ; (7, 31) -> « 31 juillet »."""
    mois, jour = mois_jour
    return f"{'1er' if jour == 1 else jour} {MOIS[mois - 1]}"


def periodes_particulieres(code_culture):
    """Indicateurs qui, pour cette culture, ne sont pas comptés du 1er avril au 31 octobre (décision 16 du contrat).
    Ex. pour le blé tendre : ["Jours de stress thermique : du 1er mai au 31 juillet"]."""
    return [f"{LIBELLES_INDICATEURS[indicateur]} : du {_date_en_texte(debut)} au {_date_en_texte(fin)}"
            for (culture, indicateur), (debut, fin) in FENETRES_PAR_CULTURE.items()
            if culture == code_culture]


# Codes d'erreur du module de DATA (partie D du contrat) -> message pour l'utilisateur
MESSAGES_ERREURS_DATA = {
    "CULTURE_INCONNUE": "La culture choisie n'est pas disponible.",
    "MODELE_INCONNU": "Le modèle climatique n'est pas disponible.",
    "COMMUNE_INCONNUE": "La commune choisie n'est pas disponible.",
    "SERIE_VIDE": "Données climatiques indisponibles pour cette sélection.",
    "DONNEES_INSUFFISANTES": "Attention : trop de données climatiques manquantes pour un calcul fiable.",
    "SERIE_INVALIDE": "Les données climatiques reçues sont incohérentes.",
}
MESSAGE_ERREUR_INTERNE = "Une erreur interne est survenue. Veuillez réessayer plus tard."
MESSAGE_SERVICE_INDISPONIBLE = "Le service est momentanément indisponible. Veuillez réessayer plus tard."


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


def obtenir_series(code_insee, horizon):
    """Demande la série des 2 modèles EN MÊME TEMPS (2 appels en parallèle : l'attente ne double pas).
    Renvoie ({modele: serie} pour les modèles qui ont répondu, [erreurs des autres])."""
    with ThreadPoolExecutor(max_workers=len(MODELES)) as executeur:
        en_cours = {modele: executeur.submit(obtenir_serie, code_insee, modele, horizon) for modele in MODELES}
    series, erreurs = {}, []
    for modele, tache in en_cours.items():
        try:
            series[modele] = tache.result()
        except ClientAPIErreur as erreur:
            current_app.logger.warning("Client API (%s) : %s", modele, erreur)
            erreurs.append(erreur)
    return series, erreurs


def depuis_un_modele(resultats, modele):
    """Met les résultats d'UN seul modèle au même format que la fourchette (min = max)."""
    return {
        indicateur: r if "erreur" in r else {
            "indicateur": indicateur, "unite": r["unite"], "min": r["valeur"], "max": r["valeur"],
            "verdict": r["verdict"], "accord": None, "facteur_limitant": r.get("facteur_limitant"),
            "par_modele": {modele: r}}
        for indicateur, r in resultats.items()
    }


def calculer_pour(choix):
    """Parcours complet : séries Open-Meteo des 2 modèles -> chaîne DATA (calcul + enregistrement).
    Renvoie (resultats, modeles_utilises, None) ou (None, None, message_d_erreur)."""
    # 1. Les 2 séries climatiques (client API + cache)
    series, erreurs_api = obtenir_series(choix["code_insee"], choix["horizon"])
    if not series:
        return None, None, erreurs_api[0].message      # aucun modèle : DATA n'est PAS appelé (partie D)

    # 2. La chaîne de DATA : calcule les indicateurs ET les enregistre dans Fact_Indicateur
    identite = {"id_session": obtenir_id_session(), "id_utilisateur": session.get("id_utilisateur")}
    try:
        if len(series) == len(MODELES):
            resultats = calculer_fourchette(series, choix["culture"], choix["horizon"], **identite)
        else:
            # Un seul modèle a répondu : on affiche quand même son résultat (décision 14 du contrat)
            modele, serie = next(iter(series.items()))
            resultats = depuis_un_modele(calculer_et_enregistrer(
                serie, choix["culture"], choix["horizon"], modele, **identite), modele)
    except Exception:
        # base indisponible, enregistrement impossible... : le détail va dans les logs
        current_app.logger.exception("Calcul ou enregistrement impossible")
        return None, None, MESSAGE_SERVICE_INDISPONIBLE

    # 3. Un résultat peut être un objet d'erreur (partie D du contrat)
    if "erreur" in resultats:                            # erreur qui concerne tout le calcul
        resultats = {"tout": resultats}
    erreurs = [r for r in resultats.values() if "erreur" in r]
    if erreurs:
        current_app.logger.error("Erreur DATA : %s", erreurs[0])
        return None, None, MESSAGES_ERREURS_DATA.get(erreurs[0]["erreur"], MESSAGE_ERREUR_INTERNE)

    return resultats, list(series), None


def lire_graphiques(code_insee, culture):
    """Courbes d'évolution (E3) lues dans les résultats précalculés par DATA, prêtes à dessiner.
    Le graphique est un PLUS : s'il est indisponible (base, précalcul pas encore fait), la page s'affiche
    quand même, avec un message. Renvoie {indicateur: dessin ou None}, ou None en cas d'erreur."""
    try:
        connexion = connecter()
        try:
            courbes = preparer_courbes(connexion, code_insee, culture)
        finally:
            connexion.close()
    except Exception:
        current_app.logger.warning("Courbes d'évolution indisponibles", exc_info=True)
        return None
    return {indicateur: dessiner_courbe(courbe) for indicateur, courbe in courbes.items()}


@bp_carte.route("/carte")
def index():
    # 1. Les listes de choix viennent de la base
    try:
        communes = lister_communes()
        cultures = lister_cultures()
    except SQLAlchemyError:
        current_app.logger.exception("Lecture des référentiels impossible")
        return render_template(
            "carte.html", communes=[], cultures=[], horizons=HORIZONS, choix={},
            erreur=MESSAGE_SERVICE_INDISPONIBLE, resultats=None, modeles=MODELES, modeles_utilises=None,
            libelles_indicateurs=LIBELLES_INDICATEURS, libelles_verdicts=LIBELLES_VERDICTS,
            noms_courts=NOMS_COURTS_MODELES,
        ), 503

    # 2. Les choix de l'utilisateur, lus dans l'adresse
    choix = {
        "code_insee": request.args.get("code_insee", ""),
        "culture": request.args.get("culture", ""),
        "horizon": request.args.get("horizon", ""),
    }

    # 3. Si le formulaire a été envoyé : vérification, puis calcul
    erreur = None
    resultats = None
    modeles_utilises = None
    graphiques = None
    code_http = 200
    if any(choix.values()):
        erreur = verifier_choix(choix, communes, cultures)
        if erreur is not None:
            code_http = 400                     # demande invalide
        else:
            resultats, modeles_utilises, erreur = calculer_pour(choix)
            if resultats:
                graphiques = lire_graphiques(choix["code_insee"], choix["culture"])
    
    return render_template(
        "carte.html", communes=communes, cultures=cultures, horizons=HORIZONS,
        choix=choix, erreur=erreur, resultats=resultats, modeles=MODELES, modeles_utilises=modeles_utilises,
        libelles_indicateurs=LIBELLES_INDICATEURS, libelles_verdicts=LIBELLES_VERDICTS, 
        noms_courts=NOMS_COURTS_MODELES, graphiques=graphiques,
        periodes_particulieres=periodes_particulieres(choix["culture"]),
    ), code_http