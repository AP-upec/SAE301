import unittest
from unittest.mock import patch

from models import db


class TestLectureCourbe(unittest.TestCase):
    def test_refuse_viabilite(self):
        with self.assertRaises(ValueError):
            db.lire_serie_indicateur(
                id_session="session-test",
                code_insee="33063",
                code_culture="mais_grain",
                indicateur="viabilite",
                nom_modele="MRI_AGCM3_2_S",
            )

    @patch("models.db.Session")
    def test_filtre_session_et_retourne_les_lignes_dans_l_ordre(self, mock_session):
        session = mock_session.return_value.__enter__.return_value
        session.execute.return_value.mappings.return_value.all.return_value = [
            {"horizon": "reference", "annee_debut": 1991, "annee_fin": 2020, "valeur": 100},
            {"horizon": "2030", "annee_debut": 2021, "annee_fin": 2030, "valeur": 110},
        ]

        resultat = db.lire_serie_indicateur(
            id_session="session-test",
            code_insee="33063",
            code_culture="mais_grain",
            indicateur="gdd",
            nom_modele="MRI_AGCM3_2_S",
        )

        self.assertEqual(len(resultat), 2)
        params = session.execute.call_args.args[1]
        self.assertEqual(params["id_session"], "session-test")
        self.assertIn("f.id_session = :id_session", str(session.execute.call_args.args[0]))
        self.assertEqual(resultat[0]["horizon"], "reference")
        self.assertEqual(resultat[1]["horizon"], "2030")


if __name__ == "__main__":
    unittest.main()