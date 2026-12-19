"""
Tests de la clé avec id_session, de la table Ref_Bilan_Hydrique et du précalcul de la référence.
Lancer, depuis la racine du projet :   python -m tests.test_reference_bilan

Pas de réseau, pas de vraie base : les requêtes SQL de models/db.py et de data/acces_base.py sont jouées
sur une base SQLite en mémoire, avec les mêmes tables et la même clé d'unicité que sql/Script_v3.sql
(SQLite remplace MySQL ; la fonction NOW() est ajoutée à la main).
"""
import sqlite3
import sys

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models.db as db
from data.acces_base import DimsBase
from data.executeur_tests import lancer
from models.client_api import ClientAPIErreur
from scripts.precalculer_references import conseil_limite, demander, precalculer, secondes_avant_nouvel_essai

# Les mêmes tables que Script_v3.sql, réduites à ce que les requêtes utilisent (clé d'unicité identique)
TABLES = """
CREATE TABLE Dim_Commune (code_insee TEXT PRIMARY KEY, nom_commune TEXT, latitude REAL, longitude REAL);
CREATE TABLE Dim_Culture (id_culture INTEGER PRIMARY KEY AUTOINCREMENT, code_culture TEXT UNIQUE);
CREATE TABLE Dim_Modele  (id_modele INTEGER PRIMARY KEY AUTOINCREMENT, nom_modele TEXT UNIQUE);
CREATE TABLE Dim_Temps   (id_temps INTEGER PRIMARY KEY, horizon TEXT UNIQUE);
CREATE TABLE Fact_Indicateur (
    id_fait INTEGER PRIMARY KEY AUTOINCREMENT, id_session TEXT NOT NULL, id_utilisateur TEXT,
    code_insee TEXT NOT NULL, id_culture INTEGER NOT NULL, id_modele INTEGER NOT NULL, id_temps INTEGER NOT NULL,
    indicateur TEXT NOT NULL, valeur REAL, unite TEXT, verdict TEXT, nb_annees INTEGER NOT NULL,
    nb_jours_ignores INTEGER NOT NULL, date_calcul TEXT,
    UNIQUE (id_session, code_insee, id_culture, id_modele, id_temps, indicateur)
);
CREATE TABLE Ref_Bilan_Hydrique (
    code_insee TEXT NOT NULL, id_modele INTEGER NOT NULL, bilan_moyen_mm REAL NOT NULL, ecart_type_mm REAL NOT NULL,
    nb_annees INTEGER NOT NULL, date_calcul TEXT, PRIMARY KEY (code_insee, id_modele)
);
INSERT INTO Dim_Commune VALUES ('51454', 'Reims', 49.2583, 4.0317), ('31555', 'Toulouse', 43.6, 1.44);
INSERT INTO Dim_Culture (code_culture) VALUES ('vigne');
INSERT INTO Dim_Modele (nom_modele) VALUES ('MRI_AGCM3_2_S');
INSERT INTO Dim_Temps VALUES (4, '2050');
"""


def base_en_memoire():
    """Crée la base SQLite et fait pointer models.db.Session vers elle."""
    moteur = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(moteur, "connect")
    def _ajouter_now(connexion_dbapi, _):
        connexion_dbapi.create_function("NOW", 0, lambda: "2026-12-10 12:00:00")

    with moteur.begin() as c:
        for instruction in TABLES.split(";"):
            if instruction.strip():
                c.execute(text(instruction))
    db.Session = sessionmaker(bind=moteur)
    return moteur


def enregistrer(session, valeur, commune="51454"):
    db.enregistrer_fact_indicateur(
        id_session=session, id_utilisateur=None, code_insee=commune, code_culture="vigne",
        nom_modele="MRI_AGCM3_2_S", horizon="2050", indicateur="jours_gel", valeur=valeur, unite="jours",
        verdict="viable", nb_annees=1, nb_jours_ignores=0)


def lignes_fact(moteur):
    with moteur.connect() as c:
        return c.execute(text(
            "SELECT id_session, code_insee, valeur FROM Fact_Indicateur ORDER BY id_session, code_insee")).all()


# --- La clé d'unicité contient id_session -----------------------------------------------------
def test_deux_sessions_gardent_chacune_leur_ligne():
    moteur = base_en_memoire()
    enregistrer("session-A", 1.0)
    enregistrer("session-B", 2.0)          # même combinaison métier, autre visiteur
    assert [tuple(l) for l in lignes_fact(moteur)] == [("session-A", "51454", 1.0), ("session-B", "51454", 2.0)]


def test_la_meme_session_remplace_sa_propre_ligne():
    moteur = base_en_memoire()
    enregistrer("session-A", 1.0)
    enregistrer("session-A", 5.0)          # recalcul par le même visiteur : remplacement, pas doublon
    assert [tuple(l) for l in lignes_fact(moteur)] == [("session-A", "51454", 5.0)]


def test_le_recalcul_d_une_session_ne_touche_pas_les_autres_sessions_ni_les_autres_communes():
    moteur = base_en_memoire()
    enregistrer("session-A", 1.0)
    enregistrer("session-B", 2.0)
    enregistrer("session-A", 3.0, commune="31555")
    enregistrer("session-A", 9.0)          # remplace seulement (session-A, Reims)
    assert [tuple(l) for l in lignes_fact(moteur)] == \
        [("session-A", "31555", 3.0), ("session-A", "51454", 9.0), ("session-B", "51454", 2.0)]


def test_l_effacement_d_une_session_ne_touche_que_ses_lignes():
    # c'est ce que permet la nouvelle clé : l'effacement RGPD WHERE id_session = ... est sûr
    moteur = base_en_memoire()
    enregistrer("session-A", 1.0)
    enregistrer("session-B", 2.0)
    with moteur.begin() as c:
        c.execute(text("DELETE FROM Fact_Indicateur WHERE id_session = :s"), {"s": "session-A"})
    assert [tuple(l) for l in lignes_fact(moteur)] == [("session-B", "51454", 2.0)]


def test_une_ligne_sans_session_est_refusee_par_la_base():
    moteur = base_en_memoire()
    try:
        enregistrer(None, 1.0)
    except Exception:
        return
    raise AssertionError("id_session est NOT NULL : la ligne sans session aurait dû être refusée")


# --- Les scripts SQL du dépôt disent bien la même chose que ces tests -------------------------------
def _lire_sql(nom):
    """Le script sans ses commentaires (lignes commençant par --) et sans aucun espace ni retour à la ligne."""
    import os
    chemin = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sql", nom)
    with open(chemin, encoding="utf-8") as f:
        lignes = [ligne for ligne in f if not ligne.strip().startswith("--")]
    return "".join("".join(lignes).split())


CLE_ATTENDUE = "UNIQUEKEYuq_fact_metier(id_session,code_insee,id_culture,id_modele,id_temps,indicateur)"


def test_script_de_creation_a_la_cle_avec_id_session_et_la_table_de_reference():
    sql = _lire_sql("Script_v3.sql")
    assert "id_sessionVARCHAR(32)NOTNULL" in sql, "id_session doit être obligatoire dans Fact_Indicateur"
    assert CLE_ATTENDUE in sql, "la clé uq_fact_metier doit commencer par id_session"
    assert "CREATETABLERef_Bilan_Hydrique" in sql and "DROPTABLEIFEXISTSRef_Bilan_Hydrique" in sql


def test_script_de_migration_a_la_meme_cle_et_cree_la_table_de_reference():
    sql = _lire_sql("migration_sigma_et_cle_session.sql")
    assert "MODIFYid_sessionVARCHAR(32)NOTNULL" in sql
    assert "ADDUNIQUEKEYuq_fact_metier(id_session,code_insee,id_culture,id_modele,id_temps,indicateur)" in sql
    assert sql.index("ADDINDEXidx_fact_commune") < sql.index("DROPINDEXuq_fact_metier"), \
        "l'index de code_insee doit être créé AVANT de supprimer l'ancienne clé (clé étrangère, erreur #1553)"
    assert "CREATETABLEIFNOTEXISTSRef_Bilan_Hydrique" in sql
    assert "DROPTABLE" not in sql, "la migration ne doit supprimer aucune table"


def test_seuil_de_chaleur_du_ble_et_de_la_pomme_de_terre_est_30_dans_le_script_de_creation_et_dans_la_migration():
    # Décision 16 du contrat : 30 °C au lieu de 25 °C. Une base neuve (Script_v3) et une base existante
    # (migration, étape 5) doivent donner le même seuil, sinon les verdicts dépendent de la façon dont la base est née.
    creation = _lire_sql("Script_v3.sql")
    assert "('ble_tendre','Blétendre',0.0,NULL,2150.0,-4.0,30.0,500.0,15.0,22.0)" in creation
    assert "('pomme_de_terre','Pommedeterre',6.0,NULL,1500.0,-2.0,30.0,600.0,15.0,20.0)" in creation
    migration = _lire_sql("migration_sigma_et_cle_session.sql")
    assert "UPDATEDim_CultureSETseuil_stress_thermique_c=30.0WHEREcode_culture='ble_tendre'" in migration
    assert "UPDATEDim_CultureSETseuil_stress_thermique_c=30.0WHEREcode_culture='pomme_de_terre'" in migration
    assert migration.index("CREATETABLEIFNOTEXISTSRef_Bilan_Hydrique") < migration.index("UPDATEDim_Culture")


# --- Ref_Bilan_Hydrique : écriture (models/db.py) puis lecture (DimsBase) -----------------------
def lire_reference(moteur):
    with moteur.connect() as c:
        return [tuple(l) for l in c.execute(text(
            "SELECT code_insee, id_modele, bilan_moyen_mm, ecart_type_mm, nb_annees FROM Ref_Bilan_Hydrique")).all()]


def test_enregistrer_reference_bilan_ecrit_puis_remplace():
    moteur = base_en_memoire()
    db.enregistrer_reference_bilan(code_insee="51454", nom_modele="MRI_AGCM3_2_S",
                                   bilan_moyen_mm=-300.0, ecart_type_mm=40.0, nb_annees=30)
    assert lire_reference(moteur) == [("51454", 1, -300.0, 40.0, 30)]
    db.enregistrer_reference_bilan(code_insee="51454", nom_modele="MRI_AGCM3_2_S",
                                   bilan_moyen_mm=-310.5, ecart_type_mm=42.0, nb_annees=29)
    assert lire_reference(moteur) == [("51454", 1, -310.5, 42.0, 29)], "une relance doit remplacer, pas doubler"


def connexion_sqlite():
    connexion = sqlite3.connect(":memory:")
    connexion.executescript(TABLES)
    return connexion


def test_lire_reference_bilan_renvoie_la_ligne_ou_none():
    connexion = connexion_sqlite()
    connexion.execute("INSERT INTO Ref_Bilan_Hydrique VALUES ('51454', 1, -300.0, 40.0, 30, NULL)")
    dims = DimsBase(connexion)
    assert dims.lire_reference_bilan("51454", "MRI_AGCM3_2_S") == {"bilan_moyen_mm": -300.0, "ecart_type_mm": 40.0}
    assert dims.lire_reference_bilan("31555", "MRI_AGCM3_2_S") is None          # pas de ligne pour Toulouse
    assert dims.lire_reference_bilan("51454", "AUTRE_MODELE") is None            # autre modèle : pas de ligne


def test_lire_reference_bilan_table_absente_donne_un_message_clair():
    connexion = sqlite3.connect(":memory:")               # base sans la table : migration pas encore faite
    try:
        DimsBase(connexion).lire_reference_bilan("51454", "MRI_AGCM3_2_S")
    except RuntimeError as erreur:
        assert "migration_sigma_et_cle_session.sql" in str(erreur), erreur
        return
    raise AssertionError("une table absente doit donner un RuntimeError qui explique la migration")


# --- Le script de précalcul (avec une API simulée) ------------------------------------------------
def serie_de_reference():
    """3 années, un jour par an sans écart de température (ET0 = 0) : bilans annuels 10, 20, 30 -> moyenne 20, écart-type 10."""
    return [{"code_insee": "51454", "date": f"{annee}-06-01", "t_min": 15.0, "t_max": 15.0, "t_moy": 15.0, "precip": pluie}
            for annee, pluie in ((1991, 10.0), (1992, 20.0), (1993, 30.0))]


COMMUNES = [("51454", "Reims", 49.2583)]


def lancer_precalcul(obtenir_serie, communes=COMMUNES):
    enregistrees, pauses, messages = [], [], []
    resultat = precalculer(communes, "MRI_AGCM3_2_S", obtenir_serie, ClientAPIErreur,
                           lambda **champs: enregistrees.append(champs),
                           attendre=pauses.append, pause_s=70, afficher=messages.append)
    return resultat, enregistrees, pauses, messages


def test_precalcul_enregistre_la_moyenne_et_l_ecart_type():
    appels = []

    def obtenir_serie(code_insee, modele, horizon):
        appels.append((code_insee, modele, horizon))
        return serie_de_reference()

    (reussies, echecs), enregistrees, pauses, _ = lancer_precalcul(obtenir_serie)
    assert (reussies, echecs) == (1, [])
    assert appels == [("51454", "MRI_AGCM3_2_S", "reference")], "la série demandée doit être celle de la référence"
    assert enregistrees == [{"code_insee": "51454", "nom_modele": "MRI_AGCM3_2_S",
                             "bilan_moyen_mm": 20.0, "ecart_type_mm": 10.0, "nb_annees": 3}], enregistrees
    assert pauses == []


def test_precalcul_une_limite_429_fait_une_pause_puis_reessaie():
    essais = []

    def obtenir_serie(code_insee, modele, horizon):
        essais.append(1)
        if len(essais) == 1:
            raise ClientAPIErreur("indisponible", "HTTP 429")
        return serie_de_reference()

    (reussies, echecs), enregistrees, pauses, _ = lancer_precalcul(obtenir_serie)
    assert (reussies, echecs, len(enregistrees), pauses) == (1, [], 1, [70])


def test_precalcul_une_erreur_autre_que_429_n_est_pas_reessayee():
    essais = []

    def obtenir_serie(code_insee, modele, horizon):
        essais.append(1)
        raise ClientAPIErreur("indisponible", "HTTP 500")

    (reussies, echecs), enregistrees, pauses, _ = lancer_precalcul(obtenir_serie)
    assert (reussies, echecs, enregistrees, pauses, len(essais)) == (0, ["Reims"], [], [], 1)


def test_precalcul_429_trois_fois_de_suite_abandonne_la_commune():
    essais = []

    def obtenir_serie(code_insee, modele, horizon):
        essais.append(1)
        raise ClientAPIErreur("indisponible", "HTTP 429")

    (reussies, echecs), enregistrees, pauses, _ = lancer_precalcul(obtenir_serie)
    assert (reussies, echecs, enregistrees, pauses, len(essais)) == (0, ["Reims"], [], [70, 70], 3)


def test_precalcul_une_seule_annee_exploitable_n_enregistre_rien():
    def obtenir_serie(code_insee, modele, horizon):
        return serie_de_reference()[:1]                  # une seule année : pas d'écart-type possible

    (reussies, echecs), enregistrees, _, _ = lancer_precalcul(obtenir_serie)
    assert (reussies, echecs, enregistrees) == (0, ["Reims"], [])


def test_precalcul_une_commune_en_echec_n_arrete_pas_les_suivantes():
    def obtenir_serie(code_insee, modele, horizon):
        if code_insee == "31555":
            raise ClientAPIErreur("indisponible", "HTTP 500")
        return serie_de_reference()

    communes = [("31555", "Toulouse", 43.6), ("51454", "Reims", 49.2583)]
    (reussies, echecs), enregistrees, _, _ = lancer_precalcul(obtenir_serie, communes)
    assert (reussies, echecs, [e["code_insee"] for e in enregistrees]) == (1, ["Toulouse"], ["51454"])


def test_demander_renvoie_la_serie_sans_pause_quand_tout_va_bien():
    pauses = []
    serie = demander(lambda *a: [1, 2, 3], ClientAPIErreur, "51454", "MRI_AGCM3_2_S", "reference",
                     attendre=pauses.append)
    assert serie == [1, 2, 3] and pauses == []


LIMITE_DU_JOUR = ClientAPIErreur("Trop de demandes.", "HTTP 429 (Retry-After 52899 s)")      # environ 14 h 41
LIMITE_COURTE = ClientAPIErreur("Trop de demandes.", "HTTP 429 (Retry-After 60 s)")


def test_une_limite_de_la_journee_n_est_pas_attendue_ni_reessayee():
    essais, pauses = [], []

    def obtenir_serie(*a):
        essais.append(1)
        raise LIMITE_DU_JOUR

    try:
        demander(obtenir_serie, ClientAPIErreur, "51454", "MRI_AGCM3_2_S", "reference", attendre=pauses.append)
    except ClientAPIErreur:
        assert (len(essais), pauses) == (1, []), "attendre 70 s ne sert à rien : un seul essai, aucune pause"
        return
    raise AssertionError("l'erreur doit être relancée tout de suite")


def test_une_limite_courte_est_attendue_puis_reessayee():
    essais, pauses = [], []

    def obtenir_serie(*a):
        essais.append(1)
        if len(essais) == 1:
            raise LIMITE_COURTE
        return [1]

    assert demander(obtenir_serie, ClientAPIErreur, "51454", "MRI_AGCM3_2_S", "reference",
                    attendre=pauses.append) == [1] and pauses == [70]


def test_les_secondes_avant_nouvel_essai_sont_lues_dans_le_message():
    assert secondes_avant_nouvel_essai(LIMITE_DU_JOUR) == 52899
    assert secondes_avant_nouvel_essai(LIMITE_COURTE) == 60
    assert secondes_avant_nouvel_essai(ClientAPIErreur("indisponible", "HTTP 429")) is None


def test_le_conseil_n_apparait_que_pour_une_limite_longue():
    assert "14 h 41 min" in conseil_limite([str(LIMITE_DU_JOUR), str(LIMITE_COURTE)])
    assert "autre réseau" in conseil_limite([str(LIMITE_DU_JOUR)])
    assert conseil_limite([str(LIMITE_COURTE)]) is None and conseil_limite([]) is None
    assert conseil_limite([str(ClientAPIErreur("indisponible", "HTTP 500"))]) is None


def test_precalcul_limite_de_la_journee_abandonne_sans_pause_et_donne_le_conseil_une_fois():
    def obtenir_serie(*a):
        raise LIMITE_DU_JOUR

    communes = [("31555", "Toulouse", 43.6), ("51454", "Reims", 49.2583)]
    (reussies, echecs), enregistrees, pauses, messages = lancer_precalcul(obtenir_serie, communes)
    assert (reussies, echecs, enregistrees, pauses) == (0, ["Toulouse", "Reims"], [], [])
    assert len([m for m in messages if "limite de demandes" in m]) == 1, messages


if __name__ == "__main__":
    print("Tests de la clé avec id_session, de Ref_Bilan_Hydrique et du précalcul\n")
    sys.exit(lancer(globals()))
