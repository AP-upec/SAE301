"""Tests des pages d'erreur 404 et 500.
Lancer depuis la racine du projet :  python -m unittest tests.test_erreurs
"""
import unittest

from app import app


# Route qui plante exprès, pour provoquer une erreur 500 pendant le test.
# Elle n'existe que pendant les tests (ce fichier n'est pas importé par le site).
@app.route("/test-plantage")
def route_qui_plante():
    raise RuntimeError("plantage volontaire pour le test")


class TestPagesErreur(unittest.TestCase):

    def setUp(self):
        # Sans ça, Flask laisserait l'exception remonter au test au lieu d'afficher la page 500
        app.config["PROPAGATE_EXCEPTIONS"] = False
        self.client = app.test_client()

    def test_404_page_en_francais(self):
        reponse = self.client.get("/blabla")
        self.assertEqual(reponse.status_code, 404)
        self.assertIn("Page introuvable", reponse.get_data(as_text=True))

    def test_500_page_propre_sans_detail_technique(self):
        reponse = self.client.get("/test-plantage")
        texte = reponse.get_data(as_text=True)
        self.assertEqual(reponse.status_code, 500)
        self.assertIn("Erreur du serveur", texte)
        self.assertNotIn("plantage volontaire", texte)   # le visiteur ne voit pas le détail


if __name__ == "__main__":
    unittest.main()