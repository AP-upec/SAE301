"""
Chaîne DATA complète — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

    série climatique (DEV)  ->  calculer_indicateur (calcul_indicateurs.py)  ->  Fact_Indicateur (models/db.py)

Côté DEV, il n'y a qu'UNE ligne à écrire (controllers/carte.py, « étape 9 ») :

    resultats = calculer_et_enregistrer(serie, choix["culture"], choix["horizon"], MODELE, obtenir_id_session())

`resultats` est un dictionnaire {indicateur: résultat}, au format du contrat (partie B), prêt à afficher.
Un résultat qui contient la clé "erreur" n'est PAS enregistré en base : on affiche son "message".

Si l'enregistrement en base échoue (base indisponible…), l'exception remonte : le contrôleur doit
l'attraper et afficher « service momentanément indisponible » (comme pour la lecture des listes).

Pour la fourchette entre les 2 modèles climatiques (contrat v2, décisions 11 et 13) : 2 appels à l'API
(un par modèle), puis UNE ligne :

    resultats = calculer_fourchette({"MRI_AGCM3_2_S": serie_mri, "CMCC_CM2_VHR4": serie_cmcc},
                                    choix["culture"], choix["horizon"], obtenir_id_session())

Si l'API échoue pour un seul des 2 modèles, on n'appelle PAS calculer_fourchette : on appelle
calculer_et_enregistrer avec la série du modèle qui a répondu (décision 14).
"""
INDICATEURS = ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique", "viabilite")
MODELES_RETENUS = ("MRI_AGCM3_2_S", "CMCC_CM2_VHR4")      # décision 11 du contrat : toujours ces 2 modèles

# Le module s'utilise de deux façons : rangé dans le dossier data/ de l'appli (import relatif)
# ou à plat à côté des tests (import simple).
try:
    from .calcul_indicateurs import calculer_indicateur, INDICATEURS as INDICATEURS_DE_BASE, ORDRE_VERDICT
except ImportError:
    from calcul_indicateurs import calculer_indicateur, INDICATEURS as INDICATEURS_DE_BASE, ORDRE_VERDICT


def calculer_et_enregistrer(serie, code_culture, horizon, modele, id_session, id_utilisateur=None,
                            *, indicateurs=INDICATEURS, dims=None, enregistrer=None):
    """Calcule les indicateurs demandés puis enregistre chaque résultat valide dans Fact_Indicateur.

    Paramètres obligatoires : la série du contrat (partie A), le code de la culture (ex. "vigne"),
    l'horizon ("reference", "2030", "2040", "2050"), le nom du modèle et l'identifiant de session.
    `dims` et `enregistrer` ne servent qu'aux tests : par défaut, les seuils sont lus dans la base
    (fichier .env) et l'enregistrement utilise models.db.enregistrer_fact_indicateur.
    """
    if enregistrer is None:
        from models.db import enregistrer_fact_indicateur as enregistrer

    identite = {"id_session": id_session, "id_utilisateur": id_utilisateur}
    connexion = None
    if dims is None:                 # une seule connexion pour les 5 indicateurs
        try:
            from .acces_base import connecter, DimsBase
        except ImportError:
            from acces_base import connecter, DimsBase
        connexion = connecter()
        dims = DimsBase(connexion)

    resultats = {}
    try:
        for indicateur in indicateurs:
            resultat = calculer_indicateur(serie, code_culture, indicateur, horizon, modele, identite, dims)
            resultats[indicateur] = resultat
            if "erreur" in resultat:
                continue
            _enregistrer_resultat(enregistrer, resultat)
    finally:
        if connexion is not None:
            connexion.close()
    return resultats


def _enregistrer_resultat(enregistrer, resultat):
    enregistrer(
        id_session=resultat["id_session"], id_utilisateur=resultat["id_utilisateur"],
        code_insee=resultat["code_insee"], code_culture=resultat["id_culture"],
        nom_modele=resultat["modele"], horizon=resultat["horizon"],
        indicateur=resultat["indicateur"], valeur=resultat["valeur"], unite=resultat["unite"],
        verdict=resultat["verdict"], nb_annees=resultat["nb_annees"],
        nb_jours_ignores=resultat["nb_jours_ignores"],
    )


def _fusionner(indicateur, par_modele):
    """Un indicateur calculé avec les 2 modèles -> son résultat « fourchette » (contrat, partie C)."""
    resultats = [par_modele[modele] for modele in MODELES_RETENUS]
    valeurs = [r["valeur"] for r in resultats]
    verdicts = [r["verdict"] for r in resultats]
    connus = [v for v in verdicts if v is not None]
    verdict = max(connus, key=ORDRE_VERDICT.get) if connus else None     # le plus défavorable des 2

    facteur = None
    if indicateur == "viabilite":
        # les responsables, pris dans le ou les modèles dont le verdict est égal au verdict retenu
        responsables = {i for r in resultats if r["verdict"] == verdict for i in (r["facteur_limitant"] or [])}
        facteur = [i for i in INDICATEURS_DE_BASE if i in responsables] or None
    return {"indicateur": indicateur, "unite": resultats[0]["unite"],
            "min": None if None in valeurs else min(valeurs),
            "max": None if None in valeurs else max(valeurs),
            "verdict": verdict, "accord": verdicts[0] == verdicts[1], "facteur_limitant": facteur,
            "par_modele": {modele: par_modele[modele] for modele in MODELES_RETENUS}}


def calculer_fourchette(series_par_modele, code_culture, horizon, id_session, id_utilisateur=None,
                        *, indicateurs=INDICATEURS, dims=None, enregistrer=None):
    """Calcule les indicateurs avec les 2 modèles du contrat et renvoie la fourchette entre les deux.

    `series_par_modele` : {"MRI_AGCM3_2_S": série, "CMCC_CM2_VHR4": série}, exactement ces 2 clés ; chaque série
    est au format de la partie A, pour la même commune, et vient du modèle de sa clé.
    Renvoie {indicateur: résultat} avec, pour chaque indicateur : indicateur, unite, min, max, verdict (le plus
    défavorable des 2), accord (les 2 verdicts sont identiques), facteur_limitant et par_modele (le résultat
    complet de chaque modèle, partie B). Chaque modèle est enregistré séparément dans Fact_Indicateur.
    Un indicateur en erreur pour l'un des 2 modèles est renvoyé sous la forme {"erreur", "message"} et n'est
    enregistré pour aucun des 2. `dims` et `enregistrer` ne servent qu'aux tests."""
    if not isinstance(series_par_modele, dict) or set(series_par_modele) != set(MODELES_RETENUS):
        return {"erreur": "MODELES_INVALIDES",
                "message": "series_par_modele doit contenir exactement les 2 modèles : " + " et ".join(MODELES_RETENUS) + "."}
    if enregistrer is None:
        from models.db import enregistrer_fact_indicateur as enregistrer

    identite = {"id_session": id_session, "id_utilisateur": id_utilisateur}
    connexion = None
    if dims is None:                 # une seule connexion pour les 10 calculs
        try:
            from .acces_base import connecter, DimsBase
        except ImportError:
            from acces_base import connecter, DimsBase
        connexion = connecter()
        dims = DimsBase(connexion)

    try:
        calcules = {indicateur: {modele: calculer_indicateur(series_par_modele[modele], code_culture, indicateur,
                                                              horizon, modele, identite, dims)
                                 for modele in MODELES_RETENUS}
                    for indicateur in indicateurs}
    finally:
        if connexion is not None:
            connexion.close()

    # Les 2 séries doivent être de la même commune : sinon la « fourchette » n'aurait aucun sens.
    communes = {r["code_insee"] for par_modele in calcules.values() for r in par_modele.values() if "erreur" not in r}
    if len(communes) > 1:
        return {"erreur": "SERIE_INVALIDE", "message": "Les 2 séries ne sont pas de la même commune."}

    resultats = {}
    for indicateur, par_modele in calcules.items():
        en_erreur = [(modele, r) for modele, r in par_modele.items() if "erreur" in r]
        if en_erreur:
            resultats[indicateur] = {
                "erreur": en_erreur[0][1]["erreur"],
                "message": " ; ".join(f"Modèle {modele} : {r['message']}" for modele, r in en_erreur)}
            continue
        resultats[indicateur] = _fusionner(indicateur, par_modele)
        for modele in MODELES_RETENUS:
            _enregistrer_resultat(enregistrer, par_modele[modele])
    return resultats
