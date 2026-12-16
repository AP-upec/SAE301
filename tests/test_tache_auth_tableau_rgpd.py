import csv
import io
import unittest
from unittest.mock import patch

from app import app
from models.fact_indicateur import lire_resultats_session


class FonctionnalitesCompteTableauRgpdTests(unittest.TestCase):
    RESULTATS = [
        {
            "horizon": "reference",
            "code_insee": "51454",
            "nom_commune": "Reims",
            "code_culture": "vigne",
            "nom_culture": "Vigne",
            "nom_modele": "MRI_AGCM3_2_S",
            "indicateur": "jours_gel",
            "valeur": 0.6,
            "unite": "jours/an",
            "verdict": "a_risque",
        },
        {
            "horizon": "2050",
            "code_insee": "51454",
            "nom_commune": "Reims",
            "code_culture": "vigne",
            "nom_culture": "Vigne",
            "nom_modele": "MRI_AGCM3_2_S",
            "indicateur": "jours_gel",
            "valeur": 0.2,
            "unite": "jours/an",
            "verdict": "viable",
        },
        {
            "horizon": "reference",
            "code_insee": "21231",
            "nom_commune": "Dijon",
            "code_culture": "mais_grain",
            "nom_culture": "Maïs grain",
            "nom_modele": "EC_Earth3P_HR",
            "indicateur": "gdd",
            "valeur": 1780.0,
            "unite": "°C·j",
            "verdict": "a_risque",
        },
    ]

    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["id_session"] = "a" * 32

    def test_formulaires_inscription_connexion_et_consentement(self):
        inscription = self.client.get("/inscription")
        connexion = self.client.get("/connexion")

        self.assertEqual(inscription.status_code, 200)
        self.assertIn(b'name="email"', inscription.data)
        self.assertIn(b'name="mot_de_passe"', inscription.data)
        self.assertIn(b'name="consentement"', inscription.data)
        self.assertIn(b"politique de confidentialit", inscription.data.lower())
        self.assertEqual(connexion.status_code, 200)
        self.assertIn(b'name="email"', connexion.data)
        self.assertIn(b'name="mot_de_passe"', connexion.data)

    def test_inscription_refusee_sans_consentement(self):
        response = self.client.post("/inscription", data={
            "email": "visiteur@example.org",
            "mot_de_passe": "mot-de-passe-test",
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("consentement".encode(), response.data.lower())
        self.assertNotIn(b"mot-de-passe-test", response.data)

    def test_soumission_compte_ne_pretend_pas_enregistrer_un_compte(self):
        response = self.client.post("/inscription", data={
            "email": "visiteur@example.org",
            "mot_de_passe": "mot-de-passe-test",
            "consentement": "oui",
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn("pas encore activ".encode(), response.data.lower())
        self.assertNotIn(b"mot-de-passe-test", response.data)

    def test_tableau_affiche_la_session_et_recherche_par_commune(self):
        with patch(
            "controllers.tableau.lire_resultats_session", return_value=self.RESULTATS
        ) as lire_resultats:
            response = self.client.get(
                "/tableau?horizon=2050&culture=vigne&q=Reims"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        lire_resultats.assert_called_once_with("a" * 32)
        self.assertIn(b"2050", response.data)
        self.assertIn("Référence".encode(), response.data)
        self.assertIn(b"Vigne", response.data)
        self.assertEqual(response.data.count(b"<td>Reims</td>"), 2)
        self.assertNotIn(b"<td>Dijon</td>", response.data)
        self.assertNotIn(b"<td>reference</td>", response.data)

    def test_recherche_reconnait_libelle_indicateur_affiche(self):
        resultat_bilan = {
            **self.RESULTATS[0],
            "indicateur": "bilan_hydrique",
            "valeur": -125.0,
            "unite": "mm/an",
        }
        with patch(
            "controllers.tableau.lire_resultats_session", return_value=[resultat_bilan]
        ):
            response = self.client.get("/tableau?q=Bilan+hydrique")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Bilan hydrique", response.data)
        self.assertIn(b"-125.0", response.data)

    def test_tableau_ne_propose_plus_de_filtres_de_calcul(self):
        with patch(
            "controllers.tableau.lire_resultats_session", return_value=self.RESULTATS
        ):
            response = self.client.get(
                "/tableau?horizon=2050&culture=vigne&commune=51454&modele=MRI_AGCM3_2_S"
            )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"<select", response.data)
        self.assertIn(b"Dijon", response.data)
        self.assertIn(b"MRI_AGCM3_2_S", response.data)
        self.assertIn(b"EC_Earth3P_HR", response.data)

    def test_export_csv_reutilise_la_recherche_et_neutralise_les_formules(self):
        resultats = [
            {**self.RESULTATS[0], "nom_culture": '=HYPERLINK("https://exemple.invalid")'},
            self.RESULTATS[1],
            self.RESULTATS[2],
        ]
        with patch("controllers.tableau.lire_resultats_session", return_value=resultats):
            response = self.client.get("/tableau/export.csv?q=Reims")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.content_type)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        rows = list(csv.reader(
            io.StringIO(response.get_data(as_text=True).lstrip("\ufeff")), delimiter=";"
        ))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(len(row) == 8 for row in rows))
        self.assertEqual(rows[1][0], "reference")
        self.assertTrue(rows[1][2].startswith("'="))
        self.assertEqual(rows[1][3], "MRI_AGCM3_2_S")

    def test_tableau_pagine_les_resultats_en_conservant_la_recherche(self):
        resultats = [
            {**self.RESULTATS[0], "nom_commune": f"Ville {numero}"}
            for numero in range(21)
        ]
        with patch("controllers.tableau.lire_resultats_session", return_value=resultats):
            response = self.client.get("/tableau?page=2&q=Ville")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Page 2 sur 2", response.data)
        self.assertIn(b"Ville 20", response.data)
        self.assertNotIn(b"Ville 0</td>", response.data)

    def test_tableau_en_panne_base_renvoie_503_sans_trace_technique(self):
        with patch(
            "controllers.tableau.lire_resultats_session",
            side_effect=RuntimeError("details SQL privés"),
        ):
            response = self.client.get("/tableau")

        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"details SQL priv", response.data)

    def test_pages_legales_sont_accessibles_depuis_le_pied_de_page(self):
        accueil = self.client.get("/")
        confidentialite = self.client.get("/confidentialite")
        mentions = self.client.get("/mentions-legales")

        self.assertEqual(confidentialite.status_code, 200)
        self.assertIn("climat-ture@gmail.com".encode(), confidentialite.data)
        self.assertIn("CNIL".encode(), confidentialite.data)
        self.assertEqual(mentions.status_code, 200)
        self.assertIn(b"AlwaysData", mentions.data)
        self.assertIn(b"/confidentialite", accueil.data)
        self.assertIn(b"/mentions-legales", accueil.data)

    def test_csp_et_javascript_externe_pour_le_message_d_attente(self):
        with patch("controllers.carte.lister_communes", return_value=[]), patch(
            "controllers.carte.lister_cultures", return_value=[]
        ):
            page = self.client.get("/carte")
        script = self.client.get("/static/js/attente.js")

        self.assertEqual(page.status_code, 200)
        self.assertIn("default-src 'self'", page.headers["Content-Security-Policy"])
        self.assertIn(b"static/js/attente.js", page.data)
        self.assertNotIn(b"<script>", page.data.lower())
        self.assertNotIn(b"style=", page.data.lower())
        self.assertEqual(script.status_code, 200)
        self.assertIn("Calcul en cours".encode(), script.data)
        self.assertIn(b"disabled", script.data)
        script.close()

    def test_lecture_des_resultats_est_limitee_a_la_session_demandee(self):
        session_db = unittest.mock.Mock()
        resultat = unittest.mock.Mock()
        resultat.mappings.return_value.all.return_value = [{"horizon": "reference"}]
        session_db.execute.return_value = resultat

        with patch("models.fact_indicateur.Session", return_value=session_db):
            lignes = lire_resultats_session("b" * 32)

        self.assertEqual(lignes, [{"horizon": "reference"}])
        statement, parameters = session_db.execute.call_args.args
        self.assertIn("f.id_session = :id_session", str(statement))
        self.assertIn("m.nom_modele", str(statement))
        self.assertIn("JOIN Dim_Modele", str(statement))
        self.assertEqual(parameters, {"id_session": "b" * 32})
        session_db.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()