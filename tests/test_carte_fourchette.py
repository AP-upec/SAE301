"""Tests de la page Carte avec les 2 modèles climatiques (fourchette, repli sur un modèle, verdict justifié).
Les séries et les calculs sont simulés : ni réseau, ni base de données.
Lancer depuis la racine du projet :  python -m unittest tests.test_carte_fourchette
"""
import unittest

import controllers.carte as carte
from app import app
from models.client_api import ClientAPIErreur

MRI, CMCC = "MRI_AGCM3_2_S", "CMCC_CM2_VHR4"
ADRESSE = "/carte?code_insee=51454&culture=vigne&horizon=2050"


def resultat(indicateur, valeur, verdict, modele, facteur=None):
    """Un résultat d'un modèle, au format de la partie B du contrat."""
    return {"indicateur": indicateur, "valeur": valeur, "unite": None if indicateur == "viabilite" else "jours",
            "verdict": verdict, "facteur_limitant": facteur, "modele": modele,
            "periode": "2041-2050", "nb_annees": 10, "nb_jours_ignores": 0}


def resultats_un_modele(modele, verdict_bilan):
    pire = verdict_bilan
    return {
        "jours_gel": resultat("jours_gel", 0.0, "viable", modele),
        "bilan_hydrique": resultat("bilan_hydrique", -250.0, verdict_bilan, modele),
        "viabilite": resultat("viabilite", None, pire, modele,
                              None if pire == "viable" else ["bilan_hydrique"]),
    }


def fausse_fourchette(series, culture, horizon, id_session, id_utilisateur=None):
    """Imite calculer_fourchette de DATA : 2 modèles qui ne sont pas d'accord sur le bilan hydrique."""
    par = {MRI: resultats_un_modele(MRI, "viable"), CMCC: resultats_un_modele(CMCC, "non_viable")}
    sortie = {}
    for ind in ("jours_gel", "bilan_hydrique", "viabilite"):
        a, b = par[MRI][ind], par[CMCC][ind]
        valeurs = [a["valeur"], b["valeur"]] if ind != "bilan_hydrique" else [-250.0, -320.0]
        verdict = "non_viable" if "non_viable" in (a["verdict"], b["verdict"]) else a["verdict"]
        sortie[ind] = {"indicateur": ind, "unite": a["unite"],
                       "min": None if None in valeurs else min(valeurs),
                       "max": None if None in valeurs else max(valeurs),
                       "verdict": verdict, "accord": a["verdict"] == b["verdict"],
                       "facteur_limitant": ["bilan_hydrique"] if ind == "viabilite" else None,
                       "par_modele": {MRI: {**a, "valeur": valeurs[0]}, CMCC: {**b, "valeur": valeurs[1]}}}
    return sortie


class TestCarteFourchette(unittest.TestCase):

    def setUp(self):
        self.anciens = {nom: getattr(carte, nom) for nom in
                        ("obtenir_serie", "calculer_fourchette", "calculer_et_enregistrer",
                                                  "lister_communes", "lister_cultures", "lire_graphiques")}
        carte.lire_graphiques = lambda code_insee, culture: None     # le graphique a ses propres tests
        carte.lister_communes = lambda: [("51454", "Reims")]
        carte.lister_cultures = lambda: [("vigne", "Vigne")]
        carte.calculer_fourchette = fausse_fourchette
        carte.calculer_et_enregistrer = (
            lambda serie, culture, horizon, modele, id_session, id_utilisateur=None:
            resultats_un_modele(modele, "a_risque"))
        self.appels = []

        def serie_ok(code_insee, modele, horizon):
            self.appels.append(modele)
            return [{"code_insee": code_insee, "date": "2045-05-01"}]
        carte.obtenir_serie = serie_ok
        self.client = app.test_client()

    def tearDown(self):
        for nom, valeur in self.anciens.items():
            setattr(carte, nom, valeur)

    def page(self):
        reponse = self.client.get(ADRESSE)
        return reponse.status_code, reponse.get_data(as_text=True)

    def test_deux_modeles_affiche_la_fourchette(self):
        code, texte = self.page()
        self.assertEqual(code, 200)
        self.assertEqual(sorted(self.appels), sorted([MRI, CMCC]))       # un appel par modèle
        self.assertIn("de -320.0 à -250.0", texte)                         # la fourchette
        self.assertIn("MRI : -250.0", texte)                               # le détail par modèle
        self.assertIn("CMCC : -320.0", texte)

    def test_desaccord_des_modeles_et_verdict_justifie(self):
        code, texte = self.page()
        self.assertIn("Non viable", texte)                                 # le plus défavorable
        self.assertIn("ne sont pas d'accord", texte)
        self.assertIn("Ce verdict est dû à", texte)
        self.assertIn("Bilan hydrique", texte)

    def test_un_seul_modele_disponible(self):
        def serie_cmcc_en_panne(code_insee, modele, horizon):
            if modele == CMCC:
                raise ClientAPIErreur(carte.MESSAGE_SERVICE_INDISPONIBLE, "HTTP 503")
            return [{"code_insee": code_insee, "date": "2045-05-01"}]
        carte.obtenir_serie = serie_cmcc_en_panne
        code, texte = self.page()
        self.assertEqual(code, 200)
        self.assertIn("Un seul modèle disponible (" + MRI + ")", texte)
        self.assertIn("À risque", texte)

    def test_aucun_modele_disponible(self):
        def toujours_en_panne(code_insee, modele, horizon):
            raise ClientAPIErreur("Le service climatique ne répond pas pour le moment.", "HTTP 503")
        carte.obtenir_serie = toujours_en_panne
        code, texte = self.page()
        self.assertIn("ne répond pas", texte)
        self.assertNotIn("Ce verdict est dû à", texte)

    def test_base_en_panne(self):
        def panne(*args, **kwargs):
            raise RuntimeError("base injoignable")
        carte.calculer_fourchette = panne
        code, texte = self.page()
        self.assertIn("momentanément indisponible", texte)
        self.assertNotIn("injoignable", texte)


    def test_periode_propre_a_la_culture(self):
        # Vigne : pas d'exception, seulement la période par défaut
        code, texte = self.page()
        self.assertNotIn("Période propre à cette culture", texte)
        # Blé tendre : le stress thermique est compté du 1er mai au 31 juillet (décision 16)
        carte.lister_cultures = lambda: [("ble_tendre", "Blé tendre")]
        texte = self.client.get("/carte?code_insee=51454&culture=ble_tendre&horizon=2050").get_data(as_text=True)
        self.assertIn("Période propre à cette culture", texte)
        self.assertIn("du 1er mai au 31 juillet", texte)

if __name__ == "__main__":
    unittest.main()
