import sqlite3
import unittest
from data.acces_base import DimsBase


class TestListerDonneesCarte(unittest.TestCase):
    def test_filtre_session_precalcul(self):
        conn = sqlite3.connect(":memory:")
        try:
            cur = conn.cursor()
            cur.executescript("""
            CREATE TABLE Dim_Commune (code_insee TEXT PRIMARY KEY, nom_commune TEXT, latitude REAL, longitude REAL);
            CREATE TABLE Dim_Culture (id_culture INTEGER PRIMARY KEY, code_culture TEXT, nom_culture TEXT);
            CREATE TABLE Dim_Modele (id_modele INTEGER PRIMARY KEY, nom_modele TEXT);
            CREATE TABLE Dim_Temps (id_temps INTEGER PRIMARY KEY, horizon TEXT, annee_debut INTEGER, annee_fin INTEGER);
            CREATE TABLE Fact_Indicateur (
                id_fait INTEGER PRIMARY KEY AUTOINCREMENT,
                id_session TEXT,
                code_insee TEXT, id_culture INTEGER, id_modele INTEGER, id_temps INTEGER,
                indicateur TEXT, valeur REAL, unite TEXT, verdict TEXT, nb_annees INTEGER, nb_jours_ignores INTEGER
            );

            INSERT INTO Dim_Commune VALUES ('51454', 'Reims', 49.2583, 4.0317);
            INSERT INTO Dim_Culture VALUES (1, 'vigne', 'Vigne');
            INSERT INTO Dim_Modele VALUES (1, 'MRI_AGCM3_2_S');
            INSERT INTO Dim_Temps VALUES (1, 'reference', 1991, 2020);

            INSERT INTO Fact_Indicateur (id_session, code_insee, id_culture, id_modele, id_temps, indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores)
            VALUES ('visiteur-123', '51454', 1, 1, 1, 'jours_gel', 0.0, 'j/an', 'viable', 30, 0);

            INSERT INTO Fact_Indicateur (id_session, code_insee, id_culture, id_modele, id_temps, indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores)
            VALUES ('precalcul-carte', '51454', 1, 1, 1, 'jours_gel', 8.0, 'j/an', 'non_viable', 30, 0);
            """)

            lignes = DimsBase(conn, marqueur="?").lister_donnees_carte("vigne", "reference", "MRI_AGCM3_2_S")
            self.assertEqual(len(lignes), 1)
            self.assertEqual(lignes[0]["code_insee"], "51454")
            self.assertEqual(lignes[0]["valeur"], 8.0)
            self.assertEqual(lignes[0]["verdict"], "non_viable")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()