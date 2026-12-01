import unittest
from unittest.mock import patch

from models.calcul import _lire_culture


class LireCultureSchemaTests(unittest.TestCase):
    def test_reads_numeric_culture_id_using_database_column_name(self):
        session_patch = patch("models.calcul.Session")
        session = session_patch.start()
        self.addCleanup(session_patch.stop)
        session_instance = session.return_value
        row = (1, 6.0, 30.0, 2500.0, 0.0, 35.0, 500.0)

        def execute(statement, params):
            sql = str(statement)
            if "plafond_gdd_c" not in sql or "seuil_stress_thermique_c" not in sql:
                raise RuntimeError("Unknown column in Dim_Culture")
            result = unittest.mock.Mock()
            result.first.return_value = row
            return result

        session_instance.execute.side_effect = execute

        culture = _lire_culture("1")

        self.assertIsNotNone(culture)
        self.assertEqual(culture["id_culture"], 1)
        self.assertEqual(culture["plafond_gdd_c"], 30.0)


if __name__ == "__main__":
    unittest.main()