"""
Données pour la carte — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S50, Arthy)

DimsBase.lister_donnees_carte (acces_base.py) renvoie UNE LIGNE par (commune, modèle, indicateur).
La carte, elle, veut UN POINT par commune. Ce module fait le regroupement, sans aucun calcul agronomique :
il ne fait que lire ce que DATA a déjà enregistré dans Fact_Indicateur (rien n'est inventé).

Utilisation côté DEV :
    from data.acces_base import connecter, DimsBase
    from data.donnees_carte import preparer_donnees_carte

    connexion = connecter()
    try:
        points = preparer_donnees_carte(DimsBase(connexion), "vigne", "2050")      # tous les modèles
    finally:
        connexion.close()
    # points est une liste de dictionnaires, directement utilisable avec jsonify(points)

Format d'un point : voir docs/DONNEES-CARTE.md.

Règles de regroupement (à justifier à l'oral) :
  - le verdict d'une commune est le PIRE verdict de ses modèles (principe de précaution, comme « viabilite »
    qui est déjà le pire des quatre indicateurs) ; `verdict_min` donne le meilleur, pour montrer l'incertitude ;
  - la fourchette d'un indicateur est (valeur_min, valeur_max) sur les modèles ; avec un seul modèle, min = max ;
  - une commune sans résultat en base est renvoyée avec `calcule: False` et `verdict: None` (point gris),
    on ne devine jamais un verdict.
"""

ORDRE_VERDICT = {"viable": 0, "a_risque": 1, "non_viable": 2}


def _pire(verdicts):
    """Pire verdict d'une liste (ignore les None). None si la liste est vide."""
    connus = [v for v in verdicts if v in ORDRE_VERDICT]
    return max(connus, key=ORDRE_VERDICT.__getitem__) if connus else None


def _meilleur(verdicts):
    connus = [v for v in verdicts if v in ORDRE_VERDICT]
    return min(connus, key=ORDRE_VERDICT.__getitem__) if connus else None


def _periode(ligne):
    if ligne.get("annee_debut") is None or ligne.get("annee_fin") is None:
        return None
    return f"{ligne['annee_debut']}-{ligne['annee_fin']}"


def agreger_par_commune(lignes):
    """Transforme les lignes de lister_donnees_carte en un dictionnaire par commune.
    Renvoie une liste triée par code_insee."""
    communes = {}
    for ligne in lignes:
        code = ligne["code_insee"]
        point = communes.get(code)
        if point is None:
            point = communes[code] = {
                "code_insee": code,
                "nom_commune": ligne["nom_commune"],
                "latitude": ligne["latitude"],
                "longitude": ligne["longitude"],
                "code_culture": ligne["code_culture"],
                "nom_culture": ligne["nom_culture"],
                "horizon": ligne["horizon"],
                "periode": _periode(ligne),
                "calcule": True,
                "_viabilite": {},      # {modèle: verdict}
                "_indicateurs": {},    # {indicateur: {"unite": ..., "par_modele": {modèle: {...}}}}
            }
        modele = ligne["nom_modele"]
        if ligne["indicateur"] == "viabilite":
            point["_viabilite"][modele] = ligne["verdict"]
            continue
        bloc = point["_indicateurs"].setdefault(ligne["indicateur"], {"unite": ligne["unite"], "par_modele": {}})
        bloc["par_modele"][modele] = {"valeur": ligne["valeur"], "verdict": ligne["verdict"],
                                      "nb_annees": ligne["nb_annees"],
                                      "nb_jours_ignores": ligne["nb_jours_ignores"]}

    resultat = []
    for code in sorted(communes):
        point = communes[code]
        viabilite = point.pop("_viabilite")
        indicateurs_bruts = point.pop("_indicateurs")

        modeles = set(viabilite)
        indicateurs = {}
        for nom, bloc in sorted(indicateurs_bruts.items()):
            modeles.update(bloc["par_modele"])
            valeurs = [m["valeur"] for m in bloc["par_modele"].values() if m["valeur"] is not None]
            indicateurs[nom] = {
                "unite": bloc["unite"],
                "valeur_min": min(valeurs) if valeurs else None,
                "valeur_max": max(valeurs) if valeurs else None,
                "valeur_moy": round(sum(valeurs) / len(valeurs), 2) if valeurs else None,
                "verdict": _pire(m["verdict"] for m in bloc["par_modele"].values()),
                "par_modele": bloc["par_modele"],
            }

        verdict = _pire(viabilite.values())
        point["modeles"] = sorted(modeles)
        point["nb_modeles"] = len(modeles)
        point["verdict"] = verdict
        point["verdict_min"] = _meilleur(viabilite.values())
        point["accord_modeles"] = len(set(viabilite.values())) <= 1
        point["verdicts_par_modele"] = dict(sorted(viabilite.items()))
        # facteur limitant : les indicateurs dont le pire verdict est celui de la commune (rien si « viable »)
        point["facteurs_limitants"] = ([nom for nom, ind in indicateurs.items() if ind["verdict"] == verdict]
                                       if verdict in ("a_risque", "non_viable") else [])
        point["indicateurs"] = indicateurs
        resultat.append(point)
    return resultat


def _point_non_calcule(commune, code_culture, nom_culture, horizon):
    return {
        "code_insee": commune["code_insee"], "nom_commune": commune["nom_commune"],
        "latitude": commune["latitude"], "longitude": commune["longitude"],
        "code_culture": code_culture, "nom_culture": nom_culture, "horizon": horizon, "periode": None,
        "calcule": False, "modeles": [], "nb_modeles": 0, "verdict": None, "verdict_min": None,
        "accord_modeles": None, "verdicts_par_modele": {}, "facteurs_limitants": [], "indicateurs": {},
    }


def preparer_donnees_carte(dims, code_culture, horizon, nom_modele=None):
    """Un point par commune qui a des coordonnées : les résultats enregistrés, ou un point « non calculé »."""
    points = agreger_par_commune(dims.lister_donnees_carte(code_culture, horizon, nom_modele))
    calcules = {p["code_insee"] for p in points}
    nom_culture = points[0]["nom_culture"] if points else None
    for commune in dims.lister_communes_avec_coordonnees():
        if commune["code_insee"] not in calcules:
            points.append(_point_non_calcule(commune, code_culture, nom_culture, horizon))
    return sorted(points, key=lambda p: p["code_insee"])
