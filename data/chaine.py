"""
Chaîne DATA complète — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

    série climatique (DEV)  ->  calculer_indicateur (calcul_indicateurs.py)  ->  Fact_Indicateur (models/db.py)

Côté DEV, il n'y a qu'UNE ligne à écrire (controllers/carte.py, « étape 9 ») :

    resultats = calculer_et_enregistrer(serie, choix["culture"], choix["horizon"], MODELE, obtenir_id_session())

`resultats` est un dictionnaire {indicateur: résultat}, au format du contrat (partie B), prêt à afficher.
Un résultat qui contient la clé "erreur" n'est PAS enregistré en base : on affiche son "message".

Si l'enregistrement en base échoue (base indisponible…), l'exception remonte : le contrôleur doit
l'attraper et afficher « service momentanément indisponible » (comme pour la lecture des listes).
"""
INDICATEURS = ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique", "viabilite")

# Le module s'utilise de deux façons : rangé dans le dossier data/ de l'appli (import relatif)
# ou à plat à côté des tests (import simple).
try:
    from .calcul_indicateurs import calculer_indicateur
except ImportError:
    from calcul_indicateurs import calculer_indicateur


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
            enregistrer(
                id_session=resultat["id_session"], id_utilisateur=resultat["id_utilisateur"],
                code_insee=resultat["code_insee"], code_culture=resultat["id_culture"],
                nom_modele=resultat["modele"], horizon=resultat["horizon"],
                indicateur=resultat["indicateur"], valeur=resultat["valeur"], unite=resultat["unite"],
                verdict=resultat["verdict"], nb_annees=resultat["nb_annees"],
                nb_jours_ignores=resultat["nb_jours_ignores"],
            )
    finally:
        if connexion is not None:
            connexion.close()
    return resultats
