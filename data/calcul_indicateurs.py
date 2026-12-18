"""
Module de calcul des indicateurs — SAÉ 3.01 « Climat & Cultures » (pôle DATA)
Implémente le contrat d'interface v2 (docs/CONTRAT-INTERFACE.md).

Le module est séparé en deux :
  - ce fichier    : la logique de calcul, sans accès direct à la base (facile à tester) ;
  - acces_base.py : la lecture des seuils (Dim_Culture), de la latitude (Dim_Commune)
                    et des modèles (Dim_Modele) dans la base AlwaysData.

AUCUN seuil de culture n'est écrit dans ce fichier : ils sont tous lus en base.

Appel prévu par le contrat (6 arguments, la fonction lit la base toute seule) :
    calculer_indicateur(serie, id_culture, indicateur, horizon, modele, identite)

Pour les tests, on peut passer un 7e argument `dims` : un objet qui sait lire les dimensions
  dims.lire_culture(code_culture)          -> dict ou None
  dims.lire_commune(code_insee)            -> dict ou None   (contient "latitude")
  dims.modele_existe(nom_modele)           -> bool
  dims.lire_reference_bilan(code_insee, nom_modele)
                                           -> {"bilan_moyen_mm": ..., "ecart_type_mm": ...} ou None
                                              (bilan hydrique moyen de 1991-2020 et son écart-type d'une année
                                              à l'autre, précalculés dans la table Ref_Bilan_Hydrique)
Ainsi le même calcul marche avec la base (DimsBase) ou avec des données de test choisies.

Verdict du bilan hydrique (décision d'équipe du 10/12/2026) : il ne juge plus la taille du déficit mais son
AGGRAVATION par rapport à la référence 1991-2020, mesurée en écarts-types (σ) du bilan annuel de référence.
"""
import math
import statistics
from datetime import date

HORIZONS = {"2030": (2021, 2030), "2040": (2031, 2040), "2050": (2041, 2050),
            "reference": (1991, 2020)}
FENETRE = ((4, 1), (10, 31))          # 1er avril -> 31 octobre : période par défaut (toutes cultures, tous indicateurs)

# Exceptions à la période par défaut (décision 16 du contrat) : une période propre à UNE culture et UN indicateur.
# Chaque exception a une raison agronomique (sources dans docs/CONTRAT-INTERFACE.md, décision 16).
# Le bilan hydrique n'a jamais d'exception : sa référence 1991-2020 (Ref_Bilan_Hydrique) est calculée une seule
# fois par commune, avec la période par défaut, et doit se comparer à des valeurs calculées sur la même période.
FENETRES_PAR_CULTURE = {
    # Blé tendre : la chaleur compte de la floraison (mai) à la récolte (juillet), pas après.
    ("ble_tendre", "stress_thermique"): ((5, 1), (7, 31)),
    # Olivier : ce qui le limite, c'est le gel d'HIVER (novembre à mars). Cette période enjambe le 1er janvier :
    # pour chaque année civile, on compte janvier-mars et novembre-décembre de la même année.
    ("olivier", "jours_gel"): ((11, 1), (3, 31)),
}
INDICATEURS = ["jours_gel", "gdd", "stress_thermique", "bilan_hydrique"]
UNITES = {"jours_gel": "jours", "gdd": "°C·j", "stress_thermique": "jours", "bilan_hydrique": "mm"}
ORDRE_VERDICT = {"viable": 0, "a_risque": 1, "non_viable": 2}
SEUIL_DONNEES_MANQUANTES = 0.5        # au-delà (strictement), DONNEES_INSUFFISANTES

# Verdict du bilan hydrique : aggravation = bilan moyen de référence - bilan moyen de l'horizon (en mm),
# comparée à un multiple du σ de référence. Seuils choisis par l'équipe, sans source externe.
SEUIL_A_RISQUE_SIGMA = 0.75           # aggravation < 0,75 σ : viable
SEUIL_NON_VIABLE_SIGMA = 1.5          # aggravation > 1,5 σ  : non viable ; entre les deux (bornes comprises) : à risque


def _erreur(code, message):
    return {"erreur": code, "message": message}


def fenetre_de(code_culture, indicateur):
    """Période ((mois, jour), (mois, jour)) sur laquelle on compte cet indicateur pour cette culture."""
    return FENETRES_PAR_CULTURE.get((code_culture, indicateur), FENETRE)


def _dans_fenetre(jour, fenetre):
    """Vrai si la date `jour` est dans la période (bornes comprises). Une période dont le début est après la fin
    (novembre -> mars) enjambe le 1er janvier : on garde alors le début de l'année ET la fin de l'année."""
    debut, fin = fenetre
    mois_jour = (jour.month, jour.day)
    if debut <= fin:
        return debut <= mois_jour <= fin
    return mois_jour >= debut or mois_jour <= fin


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


# --- Bilan hydrique de référence : un total par année, puis moyenne et écart-type ---------
def bilans_annuels(serie, latitude, horizon="reference"):
    """Bilan hydrique (précipitations - ET0, en mm) de chaque année, du 1er avril au 31 octobre : {année: bilan}.

    Mêmes règles que le calcul d'un indicateur : on ne garde que la période de l'horizon et la fenêtre,
    un jour dont une donnée manque ou est aberrante est ignoré, une année sans aucun jour valide n'est pas
    comptée. Renvoie {} s'il n'y a aucun jour dans la période ou si plus de la moitié des jours sont ignorés."""
    an_debut, an_fin = HORIZONS[horizon]
    totaux, retenus, ignores = {}, 0, 0
    for ligne in serie:
        jour = date.fromisoformat(ligne["date"])
        if not (an_debut <= jour.year <= an_fin and _dans_fenetre(jour, FENETRE)):
            continue
        retenus += 1
        c = _contribution_jour("bilan_hydrique", ligne, None, latitude, jour.timetuple().tm_yday)
        if c is None:
            ignores += 1
        else:
            totaux[jour.year] = totaux.get(jour.year, 0.0) + c
    if retenus == 0 or ignores / retenus > SEUIL_DONNEES_MANQUANTES:
        return {}
    return totaux


def statistiques_reference(bilans):
    """À partir de {année: bilan} : {"bilan_moyen_mm", "ecart_type_mm", "nb_annees"}.
    L'écart-type est celui d'un échantillon (division par n - 1). Renvoie None s'il y a moins de 2 années :
    on ne peut alors pas mesurer la variation d'une année à l'autre."""
    valeurs = list(bilans.values())
    if len(valeurs) < 2:
        return None
    return {"bilan_moyen_mm": round(statistics.mean(valeurs), 2),
            "ecart_type_mm": round(statistics.stdev(valeurs), 2),
            "nb_annees": len(valeurs)}


# --- Règles de verdict (partie C du contrat) ----------------------------------
def _verdict_bilan_hydrique(valeur, horizon, ref_bilan):
    """Aggravation du bilan par rapport à la référence, en écarts-types (σ) du bilan annuel de référence.
    La référence se compare à elle-même : aucune aggravation, donc viable. Sans valeur de référence
    utilisable (ligne absente de Ref_Bilan_Hydrique, écart-type nul), pas de verdict possible : None."""
    if horizon == "reference":
        return "viable"
    if not ref_bilan or ref_bilan.get("bilan_moyen_mm") is None or ref_bilan.get("ecart_type_mm") is None:
        return None
    sigma = ref_bilan["ecart_type_mm"]
    if sigma <= 0:
        return None
    aggravation = ref_bilan["bilan_moyen_mm"] - valeur        # positif = plus sec que la référence
    if aggravation < SEUIL_A_RISQUE_SIGMA * sigma:
        return "viable"
    return "a_risque" if aggravation <= SEUIL_NON_VIABLE_SIGMA * sigma else "non_viable"


def _verdict(indicateur, valeur, culture, horizon="2050", ref_bilan=None):
    if indicateur == "gdd":
        if culture["gdd_maturite_cj"] is None:
            return None
        r = valeur / culture["gdd_maturite_cj"]
        return "viable" if r >= 1 else ("a_risque" if r >= 0.9 else "non_viable")
    if indicateur == "jours_gel":
        # valeur = nombre moyen de jours de gel PAR AN : viable sous 1 jour par an (décision 15 du contrat).
        # Avec « == 0 », un seul jour de gel en 10 ans (0,1 jour par an) classait déjà « à risque ».
        return "viable" if valeur < 1 else ("a_risque" if valeur <= 3 else "non_viable")
    if indicateur == "stress_thermique":
        return "viable" if valeur <= 5 else ("a_risque" if valeur <= 15 else "non_viable")
    if indicateur == "bilan_hydrique":
        return _verdict_bilan_hydrique(valeur, horizon, ref_bilan)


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
        # Facteur limitant (contrat, décision 12) : la LISTE des indicateurs dont le verdict est le pire,
        # dans l'ordre de INDICATEURS ; null si tout est viable (ou sans verdict).
        responsables = [r["indicateur"] for r in resultats if pire not in (None, "viable") and r["verdict"] == pire]
        return {**base, "indicateur": "viabilite", "valeur": None, "unite": None, "verdict": pire,
                "facteur_limitant": responsables or None,
                "nb_jours_ignores": max(r["nb_jours_ignores"] for r in resultats)}

    # 4. Garder les jours de la période et de la fenêtre (propre à la culture pour certains indicateurs)
    an_debut, an_fin = HORIZONS[horizon]
    fenetre = fenetre_de(id_culture, indicateur)
    dans_fenetre = [(d, l) for d, l in jours
                    if an_debut <= d.year <= an_fin and _dans_fenetre(d, fenetre)]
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

    # Le verdict du bilan hydrique compare cette moyenne à la référence 1991-2020 (précalculée, voir ci-dessus)
    ref_bilan = None
    if indicateur == "bilan_hydrique" and horizon != "reference":
        ref_bilan = dims.lire_reference_bilan(code_insee, modele)
    return {"id_session": identite["id_session"], "id_utilisateur": identite.get("id_utilisateur"),
            "code_insee": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,
            "periode": f"{an_debut}-{an_fin}", "indicateur": indicateur, "valeur": valeur,
            "unite": UNITES[indicateur], "verdict": _verdict(indicateur, valeur, culture, horizon, ref_bilan),
            "facteur_limitant": None,            # seulement renseigné pour la viabilité
            "nb_annees": nb_annees, "nb_jours_ignores": ignores}
