"""
Courbes d'évolution — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S50, Jade)

Ce que fait ce module : pour UNE commune, UNE culture et UN indicateur, il lit dans Fact_Indicateur les valeurs
des horizons « reference » (1991-2020), 2030, 2040 et 2050, et il les range pour tracer une courbe. Pour chaque
horizon, il garde la valeur des 2 modèles climatiques du contrat (décision 11) et en déduit la FOURCHETTE
(min, max) : c'est ce qui permet à DEV d'afficher l'incertitude (une bande autour de la courbe).
Il ne calcule rien d'agronomique : il ne fait que LIRE ce que DATA a déjà enregistré (rien n'est inventé).

Utilisation côté DEV :
    from data.acces_base import connecter
    from data.courbes import preparer_courbe, preparer_courbes

    connexion = connecter()
    try:
        courbe = preparer_courbe(connexion, "51454", "vigne", "gdd")        # un indicateur
        toutes = preparer_courbes(connexion, "51454", "vigne")              # les 4 indicateurs d'un coup
    finally:
        connexion.close()
    # `courbe` est un dictionnaire, directement utilisable avec jsonify(courbe). Format : docs/DONNEES-COURBES.md

D'où viennent les valeurs : par défaut, de la session technique « precalcul-carte » (le précalcul de la carte,
qui ne correspond à AUCUN visiteur : ce ne sont pas des données personnelles). Ainsi la courbe est complète quel
que soit ce que le visiteur a déjà demandé. On peut passer `id_session=` pour lire la session d'un visiteur
(qui n'aura alors que les horizons qu'il a lui-même calculés). Ni id_session ni id_utilisateur ne sortent jamais
dans le résultat.

Règles (à justifier à l'oral) :
  - seuls les 2 modèles du contrat comptent (MODELES_RETENUS) : un 3e modèle présent en base est ignoré ;
  - `min` et `max` sont pris sur les modèles qui ont une valeur ; avec un seul modèle, min = max ;
  - `verdict` d'un horizon = le PIRE des verdicts des modèles (principe de précaution, comme `calculer_fourchette`) ;
  - `accord` vaut True/False quand les 2 modèles sont présents, et None quand il n'y en a qu'un (rien à comparer) ;
  - un horizon sans résultat n'apparaît pas dans `points` : il est listé dans `horizons_manquants`, on ne le devine pas ;
  - `complet` ne vaut True que si les 4 horizons sont là avec les 2 modèles : sinon la bande est à lire avec prudence.
"""
try:
    from .chaine import MODELES_RETENUS
    from .calcul_indicateurs import ORDRE_VERDICT
except ImportError:                      # utilisé à plat, à côté des tests
    from chaine import MODELES_RETENUS
    from calcul_indicateurs import ORDRE_VERDICT

ID_SESSION_PRECALCUL = "precalcul-carte"           # le même identifiant que scripts/precalculer_carte.py
HORIZONS = ("reference", "2030", "2040", "2050")
INDICATEURS_COURBE = ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique")    # « viabilite » n'a pas de valeur


class CourbesBase:
    """Lecture de Fact_Indicateur pour les courbes. Marche avec MySQL (%s) comme avec SQLite des tests (?)."""

    def __init__(self, connexion, marqueur=None):
        self.connexion = connexion
        if marqueur is None:
            marqueur = "?" if type(connexion).__module__.startswith("sqlite3") else "%s"
        self.marqueur = marqueur

    def lister_valeurs(self, code_insee, code_culture, indicateur, id_session=ID_SESSION_PRECALCUL):
        """Toutes les lignes (tous modèles, tous horizons) d'une commune, d'une culture et d'un indicateur,
        pour une session. Triées par période puis par modèle."""
        m = self.marqueur
        requete = f"""
            SELECT c.code_insee, c.nom_commune, cu.code_culture, cu.nom_culture,
                   t.horizon, t.annee_debut, t.annee_fin, mo.nom_modele,
                   f.indicateur, f.valeur, f.unite, f.verdict, f.nb_annees, f.nb_jours_ignores
            FROM Fact_Indicateur AS f
            INNER JOIN Dim_Commune AS c ON c.code_insee = f.code_insee
            INNER JOIN Dim_Culture AS cu ON cu.id_culture = f.id_culture
            INNER JOIN Dim_Modele AS mo ON mo.id_modele = f.id_modele
            INNER JOIN Dim_Temps AS t ON t.id_temps = f.id_temps
            WHERE f.id_session = {m}
              AND c.code_insee = {m}
              AND cu.code_culture = {m}
              AND f.indicateur = {m}
            ORDER BY t.annee_debut ASC, mo.nom_modele ASC
        """
        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, (id_session, code_insee, code_culture, indicateur))
            lignes = curseur.fetchall()
            noms = [colonne[0] for colonne in curseur.description] if curseur.description else []
        finally:
            curseur.close()
        return [dict(zip(noms, ligne)) for ligne in lignes]


def _pire(verdicts):
    connus = [v for v in verdicts if v in ORDRE_VERDICT]
    return max(connus, key=ORDRE_VERDICT.__getitem__) if connus else None


def _point(horizon, rangees):
    """Un point de la courbe : toutes les lignes d'un même horizon (une par modèle)."""
    par_modele = {}
    for modele in MODELES_RETENUS:                       # ordre fixe : celui du contrat
        for ligne in rangees:
            if ligne["nom_modele"] == modele:
                par_modele[modele] = {"valeur": ligne["valeur"], "verdict": ligne["verdict"],
                                      "nb_annees": ligne["nb_annees"],
                                      "nb_jours_ignores": ligne["nb_jours_ignores"]}
    valeurs = [r["valeur"] for r in par_modele.values() if r["valeur"] is not None]
    verdicts = [r["verdict"] for r in par_modele.values()]
    premiere = rangees[0]
    return {
        "horizon": horizon,
        "periode": f"{premiere['annee_debut']}-{premiere['annee_fin']}",
        "annee_debut": premiere["annee_debut"],
        "annee_fin": premiere["annee_fin"],
        "min": min(valeurs) if valeurs else None,
        "max": max(valeurs) if valeurs else None,
        "verdict": _pire(verdicts),
        "accord": (verdicts[0] == verdicts[1]) if len(par_modele) == len(MODELES_RETENUS) else None,
        "nb_modeles": len(par_modele),
        "modeles_manquants": [m for m in MODELES_RETENUS if m not in par_modele],
        "par_modele": par_modele,
    }


def construire_courbe(lignes, code_insee, code_culture, indicateur):
    """Transforme les lignes lues en base en une courbe (voir docs/DONNEES-COURBES.md). Sans accès à la base."""
    retenues = [l for l in lignes if l["nom_modele"] in MODELES_RETENUS]
    par_horizon = {}
    for ligne in retenues:
        par_horizon.setdefault(ligne["horizon"], []).append(ligne)
    points = [_point(h, rangees) for h, rangees in
              sorted(par_horizon.items(), key=lambda element: element[1][0]["annee_debut"])]
    presents = {p["horizon"] for p in points}
    manquants = [h for h in HORIZONS if h not in presents]
    premiere = retenues[0] if retenues else None
    return {
        "code_insee": code_insee,
        "nom_commune": premiere["nom_commune"] if premiere else None,
        "code_culture": code_culture,
        "nom_culture": premiere["nom_culture"] if premiere else None,
        "indicateur": indicateur,
        "unite": premiere["unite"] if premiere else None,
        "calcule": bool(points),
        "modeles": list(MODELES_RETENUS),
        "points": points,
        "horizons_manquants": manquants,
        "complet": bool(points) and not manquants and all(p["nb_modeles"] == len(MODELES_RETENUS) for p in points),
    }


def preparer_courbe(connexion, code_insee, code_culture, indicateur, id_session=ID_SESSION_PRECALCUL):
    """La courbe d'un indicateur pour une commune et une culture.
    Lève ValueError si l'indicateur n'est pas un des 4 indicateurs avec une valeur (pas « viabilite »)."""
    if indicateur not in INDICATEURS_COURBE:
        raise ValueError(f"Indicateur non traçable : {indicateur!r} (attendu : {', '.join(INDICATEURS_COURBE)})")
    code_insee = str(code_insee).zfill(5)                # « 05023 » ne doit jamais perdre son zéro
    lignes = CourbesBase(connexion).lister_valeurs(code_insee, code_culture, indicateur, id_session)
    return construire_courbe(lignes, code_insee, code_culture, indicateur)


def preparer_courbes(connexion, code_insee, code_culture, id_session=ID_SESSION_PRECALCUL):
    """Les 4 courbes d'une commune et d'une culture : {indicateur: courbe}."""
    return {indicateur: preparer_courbe(connexion, code_insee, code_culture, indicateur, id_session)
            for indicateur in INDICATEURS_COURBE}
