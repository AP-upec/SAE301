"""
Accès à la base AlwaysData — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

Ce fichier fait le lien entre le calcul (calcul_indicateurs.py) et la base MySQL :
  - connecter() : ouvre la connexion avec les identifiants du fichier .env
                  (jamais écrits dans le code, jamais dans l'archive : voir .env.example) ;
  - DimsBase    : lit dans la base les seuils d'une culture (Dim_Culture), la latitude d'une
                  commune (Dim_Commune), les modèles climatiques (Dim_Modele) et le bilan hydrique
                  de référence 1991-2020 (Ref_Bilan_Hydrique).

Variables attendues dans le fichier .env :
    DB_HOST, DB_PORT (facultatif, 3306 par défaut), DB_NAME, DB_USER, DB_PASSWORD
(Si le .env de l'équipe utilise d'autres noms, il suffit de les changer dans connecter().)

Pilote MySQL : PyMySQL (pip install pymysql) ou, à défaut, mysql-connector-python.
"""
import os

# Colonnes de Dim_Culture dont le calcul a besoin (le nom du seuil de stress existe en deux versions :
# « seuil_stress_thermique_c » dans le contrat, « seuil_stress_thermique » dans le script SQL v2).
COLONNES_CULTURE = ["t_base_c", "plafond_gdd_c", "gdd_maturite_cj", "seuil_gel_c", "besoin_eau_mm"]


def charger_env(chemin=None):
    """Lit un fichier .env très simple (lignes CLE=valeur) et complète os.environ.
    Les variables déjà définies dans l'environnement sont conservées."""
    if chemin is not None:
        candidats = [chemin]
    else:
        candidats = [os.path.join(os.getcwd(), ".env"),
                     os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")]
    for fichier in candidats:
        if not os.path.exists(fichier):
            continue
        with open(fichier, encoding="utf-8") as f:
            for ligne in f:
                ligne = ligne.strip()
                if not ligne or ligne.startswith("#") or "=" not in ligne:
                    continue
                cle, valeur = ligne.split("=", 1)
                os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))
        return


def connecter():
    """Ouvre une connexion à la base AlwaysData. Rien n'est enregistré tant qu'on ne fait pas commit()."""
    charger_env()
    manquantes = [nom for nom in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD") if not os.environ.get(nom)]
    if manquantes:
        raise RuntimeError("Variables manquantes (fichier .env ?) : " + ", ".join(manquantes))
    reglages: dict = {"host": os.environ["DB_HOST"], "port": int(os.environ.get("DB_PORT", "3306")),
                      "user": os.environ["DB_USER"], "password": os.environ["DB_PASSWORD"],
                      "database": os.environ["DB_NAME"]}
    try:
        import pymysql
    except ImportError:
        pymysql = None
    if pymysql is not None:
        return pymysql.connect(charset="utf8mb4", autocommit=False, **reglages)
    try:
        import mysql.connector  # type: ignore
    except ImportError as erreur:
        raise RuntimeError("Aucun pilote MySQL installé : pip install pymysql") from erreur
    connexion = mysql.connector.connect(**reglages)
    connexion.autocommit = False
    return connexion


class DimsBase:
    """Lit les dimensions dans la base. Aucune valeur n'est gardée en mémoire : chaque appel
    interroge la base, donc un seuil modifié en base change tout de suite le résultat."""

    def __init__(self, connexion, marqueur=None):
        self.connexion = connexion
        # MySQL écrit %s pour les paramètres ; SQLite (utilisé pour tester sans MySQL) écrit ?
        if marqueur is None:
            marqueur = "?" if type(connexion).__module__.startswith("sqlite3") else "%s"
        self.marqueur = marqueur

    def _lire_une_ligne(self, requete, parametres):
        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, parametres)
            ligne = curseur.fetchone()
            noms = [colonne[0] for colonne in curseur.description] if curseur.description else []
        finally:
            curseur.close()
        return None if ligne is None else dict(zip(noms, ligne))

    def lire_culture(self, code_culture):
        """Seuils d'une culture (dict) ou None si la culture n'existe pas."""
        # le marqueur est une constante interne ; la valeur de l'utilisateur passe en paramètre
        requete = f"SELECT * FROM Dim_Culture WHERE code_culture = {self.marqueur} LIMIT 1"
        try:
            ligne = self._lire_une_ligne(requete, (code_culture,))
        except Exception as erreur:
            if "code_culture" in str(erreur):
                raise RuntimeError("Dim_Culture n'a pas de colonne code_culture : "
                                   "rejouer le script SQL v2 sur la base.") from erreur
            raise
        if ligne is None:
            return None
        seuil_stress = ligne.get("seuil_stress_thermique_c", ligne.get("seuil_stress_thermique"))
        manquantes = [c for c in COLONNES_CULTURE if c not in ligne]
        if manquantes or ("seuil_stress_thermique_c" not in ligne and "seuil_stress_thermique" not in ligne):
            raise RuntimeError("Colonnes absentes de Dim_Culture : " + ", ".join(manquantes or ["seuil_stress_thermique"])
                               + " — rejouer le script SQL v2 sur la base.")
        return {"t_base_c": ligne["t_base_c"],
                "plafond_gdd_c": ligne["plafond_gdd_c"],
                "gdd_maturite_cj": ligne["gdd_maturite_cj"],
                "seuil_gel_c": ligne["seuil_gel_c"],
                "seuil_stress_thermique_c": seuil_stress,
                "besoin_eau_mm": ligne["besoin_eau_mm"]}

    def lire_commune(self, code_insee):
        """{"latitude": ...} ou None si la commune n'existe pas."""
        ligne = self._lire_une_ligne(
            f"SELECT latitude FROM Dim_Commune WHERE code_insee = {self.marqueur} LIMIT 1", (code_insee,))
        return None if ligne is None else {"latitude": ligne["latitude"]}

    def modele_existe(self, nom_modele):
        ligne = self._lire_une_ligne(
            f"SELECT 1 FROM Dim_Modele WHERE nom_modele = {self.marqueur} LIMIT 1", (nom_modele,))
        return ligne is not None

    def lire_reference_bilan(self, code_insee, nom_modele):
        """Bilan hydrique moyen de 1991-2020 et son écart-type d'une année à l'autre, pour une commune
        et un modèle : {"bilan_moyen_mm": ..., "ecart_type_mm": ...}, ou None si la ligne n'existe pas
        (il faut alors lancer python -m scripts.precalculer_references)."""
        requete = (f"SELECT r.bilan_moyen_mm, r.ecart_type_mm FROM Ref_Bilan_Hydrique r "
                   f"JOIN Dim_Modele m ON m.id_modele = r.id_modele "
                   f"WHERE r.code_insee = {self.marqueur} AND m.nom_modele = {self.marqueur} LIMIT 1")
        try:
            ligne = self._lire_une_ligne(requete, (code_insee, nom_modele))
        except Exception as erreur:
            if "Ref_Bilan_Hydrique" in str(erreur):
                raise RuntimeError("La table Ref_Bilan_Hydrique n'existe pas : "
                                   "rejouer sql/migration_sigma_et_cle_session.sql sur la base.") from erreur
            raise
        if ligne is None:
            return None
        return {"bilan_moyen_mm": ligne["bilan_moyen_mm"], "ecart_type_mm": ligne["ecart_type_mm"]}

    def lister_donnees_carte(self, code_culture, horizon, nom_modele=None, id_session="precalcul-carte"):
        """Récupère les indicateurs par commune avec coordonnées pour l'affichage sur carte."""
        m = self.marqueur
        requete = f"""
            SELECT
                c.code_insee,
                c.nom_commune,
                c.latitude,
                c.longitude,
                cu.code_culture,
                cu.nom_culture,
                t.horizon,
                t.annee_debut,
                t.annee_fin,
                mo.nom_modele,
                f.indicateur,
                f.valeur,
                f.unite,
                f.verdict,
                f.nb_annees,
                f.nb_jours_ignores
            FROM Fact_Indicateur AS f
            INNER JOIN Dim_Commune AS c
                ON c.code_insee = f.code_insee
            INNER JOIN Dim_Culture AS cu
                ON cu.id_culture = f.id_culture
            INNER JOIN Dim_Modele AS mo
                ON mo.id_modele = f.id_modele
            INNER JOIN Dim_Temps AS t
                ON t.id_temps = f.id_temps
            WHERE cu.code_culture = {m}
              AND t.horizon = {m}
              AND f.id_session = {m}
              AND c.latitude IS NOT NULL
              AND c.longitude IS NOT NULL
        """
        params = [code_culture, horizon, id_session]

        if nom_modele:
            requete += f"  AND mo.nom_modele = {m}\n"
            params.append(nom_modele)

        requete += "ORDER BY c.code_insee ASC, mo.nom_modele ASC, f.indicateur ASC"

        curseur = self.connexion.cursor()
        try:
            curseur.execute(requete, tuple(params))
            lignes = curseur.fetchall()
            noms = [colonne[0] for colonne in curseur.description] if curseur.description else []
        finally:
            curseur.close()

        resultats = []
        for ligne in lignes:
            item = dict(zip(noms, ligne))
            if item.get("code_insee") is not None:
                item["code_insee"] = str(item["code_insee"]).zfill(5)
            resultats.append(item)
        return resultats
        
    def lister_communes_avec_coordonnees(self):
        """Toutes les communes de Dim_Commune qui ont latitude ET longitude, résultat en base ou non.
        Sert à afficher en gris les communes pas encore calculées."""
        curseur = self.connexion.cursor()
        try:
            curseur.execute("SELECT code_insee, nom_commune, latitude, longitude FROM Dim_Commune "
                            "WHERE latitude IS NOT NULL AND longitude IS NOT NULL ORDER BY code_insee ASC")
            lignes = curseur.fetchall()
        finally:
            curseur.close()
        return [{"code_insee": str(c).zfill(5), "nom_commune": n, "latitude": la, "longitude": lo}
                for c, n, la, lo in lignes]
