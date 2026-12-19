"""Tests des courbes d'évolution (E3) : calcul du dessin SVG et affichage sur la page Carte.
Ni réseau ni base : les courbes de DATA sont simulées.
Lancer depuis la racine du projet :  python -m unittest tests.test_graphique
"""
import unittest

import controllers.carte as carte
from app import app
from models.graphique import HAUTEUR, MARGE_BAS, MARGE_HAUT, dessiner_courbe
from tests.test_carte_fourchette import ADRESSE, fausse_fourchette

MRI, CMCC = "MRI_AGCM3_2_S", "CMCC_CM2_VHR4"


def point(horizon, v_mri, v_cmcc, verdict):
    return {"horizon": horizon, "min": min(v_mri, v_cmcc), "max": max(v_mri, v_cmcc), "verdict": verdict,
            "par_modele": {MRI: {"valeur": v_mri}, CMCC: {"valeur": v_cmcc}}}


COURBE = {"indicateur": "gdd", "unite": "°C·j", "modeles": [MRI, CMCC], "complet": True,
          "points": [point("reference", 1100, 1150, "non_viable"), point("2030", 1250, 1300, "a_risque"),
                     point("2040", 1350, 1420, "viable"), point("2050", 1400, 1500, "viable")]}


class TestDessin(unittest.TestCase):

    def test_quatre_points_dans_l_ordre_des_horizons(self):
        g = dessiner_courbe(COURBE)
        xs = [m["x"] for m in g["marqueurs"]]
        self.assertEqual(len(xs), 4)
        self.assertEqual(xs, sorted(xs))                     # de gauche à droite : 1991-2020 -> 2050

    def test_valeur_plus_grande_dessinee_plus_haut(self):
        g = dessiner_courbe(COURBE)
        ys = [m["y"] for m in g["marqueurs"]]
        self.assertGreater(ys[0], ys[-1])                    # en SVG, y grandit vers le bas
        for y in ys:
            self.assertTrue(MARGE_HAUT <= y <= HAUTEUR - MARGE_BAS)

    def test_bande_et_une_ligne_par_modele(self):
        g = dessiner_courbe(COURBE)
        self.assertEqual(len(g["bande"].split()), 8)         # 4 points en haut + 4 en bas
        self.assertEqual(set(g["lignes"]), {MRI, CMCC})

    def test_resume_pour_lecteur_d_ecran(self):
        self.assertIn("2050 : 1400 à 1500 °C·j", dessiner_courbe(COURBE)["resume"])

    def test_courbe_vide(self):
        self.assertIsNone(dessiner_courbe({"points": [], "modeles": [MRI, CMCC]}))

    def test_valeurs_toutes_egales_sans_division_par_zero(self):
        courbe = {**COURBE, "points": [point("reference", 0, 0, "viable"), point("2050", 0, 0, "viable")]}
        self.assertIsNotNone(dessiner_courbe(courbe))

    def test_petites_valeurs_graduations_differentes(self):
        courbe = {**COURBE, "points": [point("reference", 0.0, 0.0, "viable"), point("2030", 0.1, 0.1, "viable")]}
        textes = [t["texte"] for t in dessiner_courbe(courbe)["graduations"]]
        self.assertEqual(len(set(textes)), 3)               # pas trois fois « 0.0 »


class TestPageCarte(unittest.TestCase):

    def setUp(self):
        self.anciens = {n: getattr(carte, n) for n in
                        ("obtenir_serie", "calculer_fourchette", "lister_communes", "lister_cultures",
                         "connecter", "preparer_courbes")}
        carte.lister_communes = lambda: [("51454", "Reims")]
        carte.lister_cultures = lambda: [("vigne", "Vigne")]
        carte.calculer_fourchette = fausse_fourchette
        carte.obtenir_serie = lambda code_insee, modele, horizon: [{"code_insee": code_insee, "date": "2045-05-01"}]

        class FausseConnexion:
            def close(self):
                pass
        carte.connecter = FausseConnexion
        carte.preparer_courbes = lambda connexion, code_insee, culture: {"gdd": COURBE}
        self.client = app.test_client()

    def tearDown(self):
        for n, v in self.anciens.items():
            setattr(carte, n, v)

    def test_le_graphique_est_dans_la_page(self):
        texte = self.client.get(ADRESSE).get_data(as_text=True)
        self.assertIn("Évolution jusqu", texte)
        self.assertIn("<svg", texte)
        self.assertIn('class="bande"', texte)
        self.assertNotIn("<script>", texte)                  # aucun script dans la page (règle CSP)

    def test_base_en_panne_la_page_s_affiche_quand_meme(self):
        def panne():
            raise RuntimeError("base injoignable")
        carte.connecter = panne
        reponse = self.client.get(ADRESSE)
        texte = reponse.get_data(as_text=True)
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("pas encore disponible", texte)
        self.assertIn("Viabilité", texte)                   # les résultats sont toujours là

    def test_aucune_courbe_un_seul_message(self):
        carte.preparer_courbes = lambda connexion, code_insee, culture: {"gdd": {"points": [], "modeles": []},
                                                                         "jours_gel": {"points": [], "modeles": []}}
        texte = self.client.get(ADRESSE).get_data(as_text=True)
        self.assertEqual(texte.count("pas encore disponible"), 1)
        self.assertNotIn("<svg", texte)


if __name__ == "__main__":
    unittest.main()
