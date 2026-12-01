"""
Module de calcul des indicateurs — SAÉ 3.01 « Climat & Cultures » (pôle DATA)
Implémente le contrat d'interface v1.3 (CONTRAT-INTERFACE.md).

Le module est séparé en deux :
  - ce fichier    : la logique de calcul, sans accès direct à la base (facile à tester) ;
  - acces_base.py : la lecture des seuils (Dim_Culture), de la latitude (Dim_Commune)
                    et des modèles (Dim_Modele) dans la base AlwaysData.

AUCUN seuil de culture n'est écrit dans ce fichier : ils sont tous lus en base.

Appel prévu par le contrat (6 arguments, la fonction lit la base toute seule) :
    calculer_indicateur(serie, id_culture, indicateur, horizon, modele, identite)

Pour les tests, on peut passer un 7e argument `dims` : un objet qui sait lire les dimensions
  dims.lire_culture(code_culture) -> dict ou None
  dims.lire_commune(code_insee)   -> dict ou None   (contient "latitude")
  dims.modele_existe(nom_modele)  -> bool
Ainsi le même calcul marche avec la base (DimsBase) ou avec des données de test choisies.
"""
import math
from datetime import date

HORIZONS = {"2030": (2021, 2030), "2040": (2031, 2040), "2050": (2041, 2050),
            "reference": (1991, 2020)}
FENETRE = ((4, 1), (10, 31))          # 1er avril -> 31 octobre (MVP, toutes cultures)
INDICATEURS = ["jours_gel", "gdd", "stress_thermique", "bilan_hydrique"]
UNITES = {"jours_gel": "jours", "gdd": "°C·j", "stress_thermique": "jours", "bilan_hydrique": "mm"}
ORDRE_VERDICT = {"viable": 0, "a_risque": 1, "non_viable": 2}
SEUIL_DONNEES_MANQUANTES = 0.5        # au-delà (strictement), DONNEES_INSUFFISANTES


def _erreur(code, message):
    return {"erreur": code, "message": message}


# --- ET0 par Hargreaves-Samani (FAO-56) --------------------------------------
# ET0 = 0.0023 * (Tmoy + 17.8) * sqrt(Tmax - Tmin) * Ra
def rayonnement_extraterrestre_mm_jour(latitude_deg, jour_annee):
    phi = math.radians(latitude_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi / 365 * jour_annee)
    delta = 0.409 * math.sin(2 * math.pi / 365 * jour_annee - 1.39)
    x = -math.tan(phi) * math.tan(delta)
    ws = math.acos(max(-1.0, min(1.0, x)))
    ra_mj = (24 * 60 / math.pi) * 0.0820 * dr * (
        ws * math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.sin(ws))
    return ra_mj * 0.408


def hargreaves_et0(t_min, t_max, latitude_deg, jour_annee):
    t_moy = (t_min + t_max) / 2
    ra = rayonnement_extraterrestre_mm_jour(latitude_deg, jour_annee)
    return max(0.0, 0.0023 * (t_moy + 17.8) * math.sqrt(t_max - t_min) * ra)


# --- Contribution d'un jour à un indicateur (None = jour ignoré) -------------
def _contribution_jour(indicateur, ligne, culture, latitude, jour_annee):
    # .get() : une clé absente est traitée comme une valeur manquante (null)
    t_min, t_max, precip = ligne.get("t_min"), ligne.get("t_max"), ligne.get("precip")
    if indicateur == "jours_gel":
        if t_min is None:
            return None
        return 1 if t_min < culture["seuil_gel_c"] else 0
    if indicateur == "stress_thermique":
        if t_max is None:
            return None
        return 1 if t_max > culture["seuil_stress_thermique_c"] else 0
    if indicateur == "gdd":
        if t_min is None or t_max is None or t_max < t_min:
            return None
        plafond = culture["plafond_gdd_c"]
        tx = t_max if plafond is None else min(t_max, plafond)
        return max((t_min + tx) / 2 - culture["t_base_c"], 0)
    if indicateur == "bilan_hydrique":
        if t_min is None or t_max is None or precip is None or t_max < t_min:
            return None
        return precip - hargreaves_et0(t_min, t_max, latitude, jour_annee)


# --- Règles de verdict (partie C du contrat) ----------------------------------
def _verdict(indicateur, valeur, culture):
    if indicateur == "gdd":
        if culture["gdd_maturite_cj"] is None:
            return None
        r = valeur / culture["gdd_maturite_cj"]
        return "viable" if r >= 1 else ("a_risque" if r >= 0.9 else "non_viable")
    if indicateur == "jours_gel":
        return "viable" if valeur == 0 else ("a_risque" if valeur <= 3 else "non_viable")
    if indicateur == "stress_thermique":
        return "viable" if valeur <= 5 else ("a_risque" if valeur <= 15 else "non_viable")
    if indicateur == "bilan_hydrique":
        deficit = max(0.0, -valeur)
        if deficit == 0:
            return "viable"
        return "a_risque" if deficit / culture["besoin_eau_mm"] <= 0.5 else "non_viable"


# --- La fonction du contrat --------------------------------------------------
def calculer_indicateur(serie, id_culture, indicateur, horizon, modele, identite, dims=None):
    """Appel du contrat : 6 arguments. Sans `dims`, les dimensions sont lues dans la base
    AlwaysData (identifiants dans le fichier .env, voir acces_base.py)."""
    if dims is not None:
        return _calculer(serie, id_culture, indicateur, horizon, modele, identite, dims)

    # Importé ici : pas de pilote MySQL requis pour les tests sans base.
    # Deux façons d'utiliser le module : dans un dossier-paquet de l'appli (from models.calcul_indicateurs import ...)
    # ou à plat à côté des tests (import calcul_indicateurs).
    try:
        from .acces_base import connecter, DimsBase
    except ImportError:
        from acces_base import connecter, DimsBase
    connexion = connecter()
    try:
        return _calculer(serie, id_culture, indicateur, horizon, modele, identite, DimsBase(connexion))
    finally:
        connexion.close()


def _calculer(serie, id_culture, indicateur, horizon, modele, identite, dims):
    # 1. Paramètres
    if not identite or not identite.get("id_session"):
        return _erreur("IDENTITE_MANQUANTE", "id_session est obligatoire.")
    if indicateur != "viabilite" and indicateur not in INDICATEURS:
        return _erreur("INDICATEUR_INCONNU", f"Indicateur '{indicateur}' inconnu.")
    if horizon not in HORIZONS:
        return _erreur("HORIZON_INCONNU", f"Horizon '{horizon}' inconnu.")
    culture = dims.lire_culture(id_culture)
    if culture is None:
        return _erreur("CULTURE_INCONNUE", f"La culture '{id_culture}' n'existe pas dans Dim_Culture.")
    if not dims.modele_existe(modele):
        return _erreur("MODELE_INCONNU", f"Le modèle '{modele}' n'existe pas dans Dim_Modele.")
    if not serie:
        return _erreur("SERIE_VIDE", "La série n'a aucune ligne.")

    # 2. Validité de la série (une seule commune, aucune date en double, dates bien écrites)
    codes = {l.get("code_insee") for l in serie}
    dates = [l.get("date") for l in serie]
    if None in codes:
        return _erreur("SERIE_INVALIDE", "Une ligne n'a pas de code_insee.")
    if len(codes) != 1 or len(set(dates)) != len(dates):
        return _erreur("SERIE_INVALIDE", "Plusieurs communes, ou une date en double.")
    code_insee = next(iter(codes))
    commune = dims.lire_commune(code_insee)
    if commune is None:
        return _erreur("COMMUNE_INCONNUE", f"La commune '{code_insee}' n'existe pas dans Dim_Commune.")
    try:
        jours = [(date.fromisoformat(l["date"]), l) for l in serie]
    except (ValueError, TypeError):
        return _erreur("SERIE_INVALIDE", "Une date n'est pas au format AAAA-MM-JJ.")

    # 3. Indicateur global : le plus mauvais verdict des quatre
    if indicateur == "viabilite":
        resultats = []
        for ind in INDICATEURS:
            r = _calculer(serie, id_culture, ind, horizon, modele, identite, dims)
            if "erreur" in r:
                return r
            resultats.append(r)
        verdicts = [r["verdict"] for r in resultats if r["verdict"] is not None]
        pire = max(verdicts, key=lambda v: ORDRE_VERDICT[v]) if verdicts else None
        base = {k: resultats[0][k] for k in ("id_session", "id_utilisateur", "code_insee", "id_culture",
                                              "horizon", "modele", "periode", "nb_annees")}
        return {**base, "indicateur": "viabilite", "valeur": None, "unite": None, "verdict": pire,
                "nb_jours_ignores": max(r["nb_jours_ignores"] for r in resultats)}

    # 4. Garder les jours de la période et de la fenêtre
    an_debut, an_fin = HORIZONS[horizon]
    dans_fenetre = [(d, l) for d, l in jours
                    if an_debut <= d.year <= an_fin and FENETRE[0] <= (d.month, d.day) <= FENETRE[1]]
    if not dans_fenetre:
        return _erreur("SERIE_VIDE", "Aucun jour de la série ne tombe dans la période et la fenêtre.")

    # 5. Somme sur la fenêtre. On retient les années qui ont AU MOINS UN JOUR VALIDE (contrat, partie C)
    total, ignores = 0.0, 0
    annees_valides = set()
    for d, l in dans_fenetre:
        c = _contribution_jour(indicateur, l, culture, commune["latitude"], d.timetuple().tm_yday)
        if c is None:
            ignores += 1
        else:
            total += c
            annees_valides.add(d.year)
    if ignores / len(dans_fenetre) > SEUIL_DONNEES_MANQUANTES:
        return _erreur("DONNEES_INSUFFISANTES", "Plus de la moitié des jours sont inutilisables.")

    nb_annees = len(annees_valides)          # >= 1 ici : au plus la moitié des jours est ignorée
    valeur = round(total / nb_annees, 2)     # moyenne des totaux annuels
    return {"id_session": identite["id_session"], "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,
            "periode": f"{an_debut}-{an_fin}", "indicateur": indicateur, "valeur": valeur,
            "unite": UNITES[indicateur], "verdict": _verdict(indicateur, valeur, culture),
            "nb_annees": nb_annees, "nb_jours_ignores": ignores}
