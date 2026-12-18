"""Tests de l'inscription, de la connexion et de la déconnexion (pages du site).
Lancer depuis la racine du projet :  python -m unittest tests.test_comptes_site
"""
import sqlite3
import unittest

import controllers.connexion as connexion_ctrl
from app import app

SCHEMA = """CREATE TABLE Utilisateur (id_utilisateur VARCHAR(50) PRIMARY KEY, email VARCHAR(254) NOT NULL UNIQUE,
    mot_de_passe_hash VARCHAR(255) NOT NULL, date_creation DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    consentement_le DATETIME NOT NULL);"""


class ConnexionSansFermeture:
    """Enveloppe la base SQLite : le contrôleur appelle close() après chaque requête,
    mais on veut garder la même base en mémoire pendant tout le test."""
    def __init__(self, base):
        self.base = base
    def cursor(self): return self.base.cursor()
    def commit(self): self.base.commit()
    def rollback(self): self.base.rollback()
    def close(self): pass


ConnexionSansFermeture.__module__ = "sqlite3"   # pour que ComptesBase utilise le marqueur « ? » de SQLite


class TestComptesSite(unittest.TestCase):

    def setUp(self):
        base = sqlite3.connect(":memory:")
        base.executescript(SCHEMA)
        self.base = base
        self.ancien_connecter = connexion_ctrl.connecter
        connexion_ctrl.connecter = lambda: ConnexionSansFermeture(base)
        self.client = app.test_client()

    def tearDown(self):
        connexion_ctrl.connecter = self.ancien_connecter

    def inscrire(self, email="test@exemple.fr", mdp="un-bon-mot-de-passe", consentement="oui"):
        donnees = {"email": email, "mot_de_passe": mdp}
        if consentement:
            donnees["consentement"] = consentement
        return self.client.post("/inscription", data=donnees)

    def test_inscription_cree_le_compte_et_connecte(self):
        reponse = self.inscrire()
        self.assertEqual(reponse.status_code, 302)
        with self.client.session_transaction() as s:
            self.assertIn("id_utilisateur", s)
        ligne = self.base.execute("SELECT email, mot_de_passe_hash FROM Utilisateur").fetchone()
        self.assertEqual(ligne[0], "test@exemple.fr")
        self.assertNotIn("un-bon-mot-de-passe", ligne[1])      # jamais le mot de passe en clair

    def test_inscription_sans_consentement_refusee(self):
        reponse = self.inscrire(consentement=None)
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(self.base.execute("SELECT COUNT(*) FROM Utilisateur").fetchone()[0], 0)

    def test_inscription_email_deja_utilise(self):
        self.inscrire()
        self.client.post("/deconnexion")
        reponse = self.inscrire()
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("existe déjà", reponse.get_data(as_text=True))

    def test_connexion_avec_le_bon_mot_de_passe(self):
        self.inscrire()
        self.client.post("/deconnexion")
        reponse = self.client.post("/connexion", data={"email": "test@exemple.fr", "mot_de_passe": "un-bon-mot-de-passe"})
        self.assertEqual(reponse.status_code, 302)
        page = self.client.get("/connexion").get_data(as_text=True)
        self.assertIn("Vous êtes connecté(e)", page)

    def test_connexion_refusee_sans_dire_ce_qui_est_faux(self):
        self.inscrire()
        self.client.post("/deconnexion")
        mauvais_mdp = self.client.post("/connexion", data={"email": "test@exemple.fr", "mot_de_passe": "faux-mot-de-passe"})
        email_inconnu = self.client.post("/connexion", data={"email": "inconnu@exemple.fr", "mot_de_passe": "faux-mot-de-passe"})
        for reponse in (mauvais_mdp, email_inconnu):
            self.assertEqual(reponse.status_code, 401)
            self.assertIn("E-mail ou mot de passe incorrect.", reponse.get_data(as_text=True))

    def test_deconnexion(self):
        self.inscrire()
        self.client.post("/deconnexion")
        with self.client.session_transaction() as s:
            self.assertNotIn("id_utilisateur", s)

    def test_base_en_panne_message_propre(self):
        def panne():
            raise RuntimeError("base injoignable")
        connexion_ctrl.connecter = panne
        reponse = self.client.post("/connexion", data={"email": "test@exemple.fr", "mot_de_passe": "x"})
        self.assertEqual(reponse.status_code, 503)
        self.assertNotIn("injoignable", reponse.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()