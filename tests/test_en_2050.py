"""Tests de la page « Et en 2050 ? » (cartes de France avant / après, pôle DEV).
Lancer depuis la racine du projet :  python -m unittest tests.test_en_2050
Aucune base ni réseau : on réutilise la fausse base des tests de DATA (tests/test_carte_decalage.py)."""
import unittest

import controllers.en_2050 as en_2050
from app import app
from data.donnees_carte import preparer_carte_avant_apres
from tests.test_carte_decalage import FausseBase, deux_modeles

REIMS, MONTPELLIER = "51454", "34172"


def faux_points(code_culture):
    verdicts = {}
    verdicts.update(deux_modeles(REIMS, "reference", "non_viable"))       # Reims s'améliore
    verdicts.update(deux_modeles(REIMS, "2050", "a_risque"))
    verdicts.update(deux_modeles(MONTPELLIER, "reference", "viable"))     # Montpellier se dégrade
    verdicts.update(deux_modeles(MONTPELLIER, "2050", "non_viable"))
    return preparer_carte_avant_apres(FausseBase(verdicts), code_culture, "reference", "2050")


class TestPageEn2050(unittest.TestCase):

    def setUp(self):
        self.anciens = (en_2050.lister_cultures, en_2050.lire_points)
        en_2050.lister_cultures = lambda: [("vigne", "Vigne"), ("olivier", "Olivier")]
        en_2050.lire_points = faux_points
        self.client = app.test_client()

    def tearDown(self):
        en_2050.lister_cultures, en_2050.lire_points = self.anciens

    def test_page_affiche_les_deux_cartes_et_les_evolutions(self):
        reponse = self.client.get("/en-2050")
        self.assertEqual(reponse.status_code, 200)
        texte = reponse.get_data(as_text=True)
        self.assertEqual(texte.count('class="carte-france"'), 2)               # avant et après
        self.assertIn("Montpellier : Non viable", texte)                        # info-bulle de la carte 2050
        self.assertIn('class="anneau-degrade"', texte)                          # Montpellier entourée
        self.assertIn("Pas encore calculé", texte)                              # les 8 autres : rien en base

    def test_regle_de_securite_stricte(self):
        csp = self.client.get("/en-2050").headers["Content-Security-Policy"]
        self.assertNotIn("unsafe-inline", csp)

    def test_culture_inconnue(self):
        reponse = self.client.get("/en-2050?culture=banane")
        self.assertEqual(reponse.status_code, 400)
        self.assertIn("Culture inconnue", reponse.get_data(as_text=True))

    def test_base_en_panne(self):
        def panne(code_culture):
            raise RuntimeError("base injoignable")
        en_2050.lire_points = panne
        reponse = self.client.get("/en-2050?culture=olivier")
        self.assertEqual(reponse.status_code, 503)
        texte = reponse.get_data(as_text=True)
        self.assertIn("momentanément indisponibles", texte)
        self.assertNotIn("injoignable", texte)


class TestRegrouperEvolutions(unittest.TestCase):

    def test_groupes_du_nord_au_sud(self):
        from models.carte_france import regrouper_evolutions
        groupes = regrouper_evolutions(faux_points("vigne"))
        self.assertEqual(groupes["ameliore"], ["Reims"])
        self.assertEqual(groupes["degrade"], ["Montpellier"])
        self.assertEqual(groupes["incomplet"][0], "Nancy")                     # la plus au nord des 8 restantes


if __name__ == "__main__":
    unittest.main()
