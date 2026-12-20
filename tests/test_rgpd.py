"""Tests de la page « Mes données » : effacer ses résultats, supprimer son compte (RGPD).
Une base SQLite en mémoire remplace MySQL : les tests ne touchent pas à la vraie base.
Lancer depuis la racine du projet :  python -m unittest tests.test_rgpd
"""
import sqlite3
import unittest

import controllers.rgpd as rgpd_ctrl
from app import app

SCHEMA = """
CREATE TABLE Utilisateur (id_utilisateur VARCHAR(50) PRIMARY KEY, email VARCHAR(254) NOT NULL UNIQUE,
    mot_de_passe_hash VARCHAR(255) NOT NULL, date_creation DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    consentement_le DATETIME NOT NULL);
CREATE TABLE Fact_Indicateur (id_fait INTEGER PRIMARY KEY, id_session VARCHAR(32) NOT NULL,
    id_utilisateur VARCHAR(50), indicateur VARCHAR(30));
"""
MOI = "a" * 32            # identifiant de session du visiteur de test
AUTRE = "b" * 32          # un autre visiteur
COMPTE = "c" * 32         # identifiant du compte du visiteur


class ConnexionSansFermeture:
    """Garde la même base en mémoire pendant tout le test (le contrôleur appelle close())."""
    def __init__(self, base):
        self.base = base
    def cursor(self): return self.base.cursor()
    def commit(self): self.base.commit()
    def rollback(self): self.base.rollback()
    def close(self): pass


ConnexionSansFermeture.__module__ = "sqlite3"   # marqueur « ? » de SQLite


class TestMesDonnees(unittest.TestCase):

    def setUp(self):
        base = sqlite3.connect(":memory:")
        base.executescript(SCHEMA)
        base.execute("INSERT INTO Utilisateur VALUES (?, 'moi@exemple.fr', 'hash', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                     (COMPTE,))
        lignes = [(MOI, None), (MOI, None), (AUTRE, None), ("precalcul-carte", None), (AUTRE, COMPTE)]
        base.executemany("INSERT INTO Fact_Indicateur (id_session, id_utilisateur, indicateur) VALUES (?, ?, 'gdd')",
                         lignes)
        base.commit()
        self.base = base
        self.ancien = rgpd_ctrl.connecter
        rgpd_ctrl.connecter = lambda: ConnexionSansFermeture(base)
        self.client = app.test_client()
        with self.client.session_transaction() as s:
            s["id_session"] = MOI

    def tearDown(self):
        rgpd_ctrl.connecter = self.ancien

    def nb(self, condition, parametres=()):
        return self.base.execute(f"SELECT COUNT(*) FROM Fact_Indicateur WHERE {condition}", parametres).fetchone()[0]

    def test_la_page_affiche_le_nombre_de_resultats(self):
        texte = self.client.get("/mes-donnees").get_data(as_text=True)
        self.assertIn("2 résultat(s)", texte)
        self.assertNotIn("Supprimer mon compte", texte)          # pas connecté : pas de bouton

    def test_effacer_sans_confirmation_refuse(self):
        reponse = self.client.post("/mes-donnees/effacer", data={})
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(self.nb("id_session = ?", (MOI,)), 2)

    def test_effacer_mes_resultats_seulement(self):
        reponse = self.client.post("/mes-donnees/effacer", data={"confirmation": "oui"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.nb("id_session = ?", (MOI,)), 0)
        self.assertEqual(self.nb("id_session = ?", (AUTRE,)), 2)            # l'autre visiteur garde les siens
        self.assertEqual(self.nb("id_session = 'precalcul-carte'"), 1)      # le précalcul n'est jamais touché
        with self.client.session_transaction() as s:
            self.assertNotEqual(s.get("id_session"), MOI)                   # nouvel identifiant

    def test_supprimer_compte_non_connecte_refuse(self):
        reponse = self.client.post("/compte/supprimer", data={"confirmation": "oui"})
        self.assertEqual(reponse.status_code, 401)

    def test_supprimer_mon_compte(self):
        with self.client.session_transaction() as s:
            s["id_utilisateur"] = COMPTE
        self.assertIn("Supprimer mon compte", self.client.get("/mes-donnees").get_data(as_text=True))
        reponse = self.client.post("/compte/supprimer", data={"confirmation": "oui"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(self.base.execute("SELECT COUNT(*) FROM Utilisateur").fetchone()[0], 0)
        self.assertEqual(self.nb("id_utilisateur = ?", (COMPTE,)), 0)       # ses résultats sont effacés
        self.assertEqual(self.nb("1 = 1"), 4)                               # les autres lignes restent
        with self.client.session_transaction() as s:
            self.assertNotIn("id_utilisateur", s)                           # déconnecté

    def test_base_en_panne_message_propre(self):
        def panne():
            raise RuntimeError("base injoignable")
        rgpd_ctrl.connecter = panne
        reponse = self.client.post("/mes-donnees/effacer", data={"confirmation": "oui"})
        self.assertEqual(reponse.status_code, 503)
        self.assertNotIn("injoignable", reponse.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
