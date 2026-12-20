"""Tests de scripts/carte_decalage.py : la page « décalage 2050 ».
Lancer (depuis la racine du projet) :  python -m unittest tests.test_carte_decalage
Aucune base ni réseau : une fausse base fournit les lignes que renverrait DimsBase."""
import unittest
from decimal import Decimal

from data.donnees_carte import preparer_carte_avant_apres
from scripts import carte_decalage as cd

COMMUNES = [  # (code_insee, nom, latitude, longitude) : vraies coordonnées des 10 communes du projet
    ("05023", "Briançon", 44.8978, 6.6424), ("21231", "Dijon", 47.3220, 5.0415), ("29019", "Brest", 48.3904, -4.4861),
    ("31555", "Toulouse", 43.6047, 1.4442), ("33063", "Bordeaux", 44.8378, -0.5792),
    ("34172", "Montpellier", 43.6108, 3.8767), ("35238", "Rennes", 48.1173, -1.6778),
    ("45234", "Orléans", 47.9029, 1.9093), ("51454", "Reims", 49.2583, 4.0317), ("54395", "Nancy", 48.6921, 6.1844),
]
MODELES = ("MRI_AGCM3_2_S", "CMCC_CM2_VHR4")


class FausseBase:
    """verdicts[(code_insee, horizon, modele)] = verdict de viabilité ; absent = rien en base."""

    def __init__(self, verdicts, communes=COMMUNES, nom_culture="Vigne"):
        self.verdicts, self.communes, self.nom_culture = verdicts, communes, nom_culture

    def lister_communes_avec_coordonnees(self):
        return [{"code_insee": c, "nom_commune": n, "latitude": la, "longitude": lo} for c, n, la, lo in self.communes]

    def lister_donnees_carte(self, code_culture, horizon, nom_modele=None, id_session="precalcul-carte"):
        lignes = []
        for code, nom, la, lo in self.communes:
            for modele in MODELES:
                verdict = self.verdicts.get((code, horizon, modele))
                if verdict is None or (nom_modele and nom_modele != modele):
                    continue
                lignes.append({"code_insee": code, "nom_commune": nom, "latitude": la, "longitude": lo,
                               "code_culture": code_culture, "nom_culture": self.nom_culture, "horizon": horizon,
                               "annee_debut": 1991, "annee_fin": 2020, "nom_modele": modele,
                               "indicateur": "viabilite", "valeur": None, "unite": None, "verdict": verdict,
                               "nb_annees": 10, "nb_jours_ignores": 0})
        return lignes


def deux_modeles(code, horizon, verdict):
    return {(code, horizon, m): verdict for m in MODELES}


def verdicts_exemple():
    v = {}
    v.update(deux_modeles("51454", "reference", "viable"))        # Reims : viable -> non viable (se dégrade)
    v.update(deux_modeles("51454", "2050", "non_viable"))
    v.update(deux_modeles("34172", "reference", "non_viable"))    # Montpellier : stable
    v.update(deux_modeles("34172", "2050", "non_viable"))
    v.update(deux_modeles("29019", "reference", "a_risque"))      # Brest : à risque -> viable (s'améliore)
    v.update(deux_modeles("29019", "2050", "viable"))
    v.update(deux_modeles("31555", "2050", "viable"))             # Toulouse : rien à la référence -> non comparable
    return v


def page_exemple(**options):
    base = FausseBase(verdicts_exemple(), **options)
    resultats = {"vigne": preparer_carte_avant_apres(base, "vigne", "reference", "2050")}
    return cd.construire_page(resultats, jour="20/12/2026"), resultats


class TestPage(unittest.TestCase):
    def test_la_page_contient_les_communes_et_le_resume(self):
        page, _ = page_exemple()
        for nom in ("Reims", "Montpellier", "Brest", "Toulouse", "Briançon"):
            self.assertIn(nom, page)
        self.assertIn("Se dégrade (1)</b> : Reims", page)
        self.assertIn("S'améliore (1)</b> : Brest", page)
        self.assertIn("Stable (1)</b> : Montpellier", page)

    def test_une_commune_sans_resultat_avant_est_dite_non_comparable(self):
        page, _ = page_exemple()
        self.assertIn("Non comparable (résultat manquant)", page)
        self.assertIn("Toulouse", page.split("Non comparable (résultat manquant) :")[1].split(".")[0])

    def test_chaque_verdict_a_une_couleur_un_symbole_et_un_texte(self):
        for verdict, (symbole, couleur, texte) in cd.STYLE_VERDICT.items():
            self.assertTrue(symbole and couleur.startswith("#") and texte, verdict)
        self.assertEqual(len({c for _, c, _ in cd.STYLE_VERDICT.values()}), 4)
        self.assertEqual(len({s for s, _, _ in cd.STYLE_VERDICT.values()}), 4)

    def test_le_tableau_va_du_nord_au_sud(self):
        page, _ = page_exemple()
        tableau = page.split("Tout en un tableau")[1]
        self.assertLess(tableau.index("Reims"), tableau.index("Brest"))
        self.assertLess(tableau.index("Brest"), tableau.index("Montpellier"))
        self.assertLess(tableau.index("Brest"), tableau.index("Briançon"))          # 48,39° puis 44,90°
        self.assertLess(tableau.index("Briançon"), tableau.index("Montpellier"))    # 44,90° puis 43,61°

    def test_le_texte_venant_de_la_base_est_echappe(self):
        communes = COMMUNES + [("99999", "<script>alert(1)</script>", 46.0, 2.0)]
        base = FausseBase(verdicts_exemple(), communes=communes, nom_culture="Vi<gne>")
        resultats = {"vigne": preparer_carte_avant_apres(base, "vigne", "reference", "2050")}
        page = cd.construire_page(resultats)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("Vi<gne>", page)

    def test_les_coordonnees_decimal_de_mysql_sont_acceptees(self):
        communes = [(c, n, Decimal(str(la)), Decimal(str(lo))) for c, n, la, lo in COMMUNES]
        base = FausseBase(verdicts_exemple(), communes=communes)
        resultats = {"vigne": preparer_carte_avant_apres(base, "vigne", "reference", "2050")}
        self.assertIn("Reims", cd.construire_page(resultats))

    def test_modeles_differents_avant_et_apres_sont_signales(self):
        v = {}
        v.update(deux_modeles("51454", "reference", "viable"))
        v[("51454", "2050", MODELES[0])] = "non_viable"            # un seul modèle en 2050
        base = FausseBase(v)
        resultats = {"vigne": preparer_carte_avant_apres(base, "vigne", "reference", "2050")}
        self.assertIn("pas les mêmes modèles avant et après pour Reims", cd.construire_page(resultats))

    def test_les_communes_qui_basculent_ont_un_trait_noir_seulement_apres(self):
        _, resultats = page_exemple()
        points = resultats["vigne"]
        avant = cd._carte_svg(points, "verdict_avant", "avant")
        apres = cd._carte_svg(points, "verdict_apres", "après", bascules=True)
        self.assertNotIn('stroke="#111"', avant)
        self.assertEqual(apres.count('stroke="#111"'), 1)        # seulement Reims

    def test_toutes_les_communes_et_le_contour_tiennent_dans_le_dessin(self):
        points = [(lo, la) for _, _, la, lo in COMMUNES] + list(cd.CONTOUR)
        for lo, la in points:
            x, y = cd._xy(lo, la)
            self.assertTrue(0 <= x <= cd.LARGEUR_SVG and 0 <= y <= cd.HAUTEUR_SVG, (lo, la, x, y))

    def test_lire_resultats_utilise_la_session_de_precalcul_et_les_6_cultures(self):
        base = FausseBase(verdicts_exemple())
        resultats = cd.lire_resultats(base, cd.CULTURES, "reference", "2050")
        self.assertEqual(list(resultats), list(cd.CULTURES))
        self.assertTrue(all(len(pts) == 10 for pts in resultats.values()))
        page = cd.construire_page(resultats)
        self.assertEqual(page.count('<section class="culture">'), 6)

    def test_la_page_est_autonome(self):
        page, _ = page_exemple()
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("<script", page)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))


if __name__ == "__main__":
    unittest.main()
