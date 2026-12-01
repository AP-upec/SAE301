import unittest
from unittest.mock import Mock, patch

from flask import Flask, session as flask_session

from controllers.calcul import _get_id_session
from models.fact_indicateur import enregistrer_resultat


class FactIndicateurSchemaTests(unittest.TestCase):
    def _query_result(self, row):
        result = Mock()
        result.first.return_value = row
        return result

    def _resultat(self):
        return {
            "id_session": "a" * 32,
            "id_utilisateur": None,
            "code_insee": "51454",
            "id_culture": 9,
            "horizon": "2050",
            "periode": "2041-2050",
            "modele": "MRI_AGCM3_2_S",
            "indicateur": "jours_gel",
            "valeur": 0.63,
            "unite": "jours/an",
            "verdict": "a_risque",
            "nb_annees": 10,
            "nb_jours_ignores": 0,
        }

    def test_saves_aggregate_using_year_end_in_annual_time_dimension(self):
        db_session = Mock()
        db_session.execute.side_effect = [
            self._query_result(None),
            self._query_result((1, 60)),
            None,
        ]

        with patch("models.fact_indicateur.Session", return_value=db_session):
            saved = enregistrer_resultat(self._resultat())

        self.assertTrue(saved)
        self.assertEqual(db_session.execute.call_count, 3)
        lookup_params = db_session.execute.call_args_list[1].args[1]
        self.assertEqual(lookup_params["annee_debut"], 2041)
        self.assertEqual(lookup_params["annee_fin"], 2050)
        insert_params = db_session.execute.call_args_list[2].args[1]
        self.assertEqual(insert_params["id_modele"], 1)
        self.assertEqual(insert_params["id_temps"], 60)
        db_session.commit.assert_called_once()

    def test_does_not_insert_when_model_or_period_is_missing(self):
        db_session = Mock()
        db_session.execute.side_effect = [
            self._query_result(None),
            self._query_result(None),
        ]

        with patch("models.fact_indicateur.Session", return_value=db_session):
            saved = enregistrer_resultat(self._resultat())

        self.assertFalse(saved)
        self.assertEqual(db_session.execute.call_count, 2)
        db_session.commit.assert_not_called()

    def test_session_id_fits_database_column_and_normalizes_old_uuid(self):
        app = Flask(__name__)
        app.secret_key = "test"
        with app.test_request_context("/"):
            flask_session["id_session"] = "123e4567-e89b-12d3-a456-426614174000"
            id_session = _get_id_session()

        self.assertEqual(id_session, "123e4567e89b12d3a456426614174000")
        self.assertEqual(len(id_session), 32)


if __name__ == "__main__":
    unittest.main()