"""Tests de sql/rgpd_isolation_effacement.sql (isolation et effacement RGPD).

Le fichier SQL est lu tel quel, découpé en instructions, puis joué sur une petite base SQLite qui
reproduit les colonnes utiles de Fact_Indicateur et de Utilisateur. Seule la façon d'écrire les
variables change (@id_session_rgpd devient :s) : les requêtes sont celles du fichier.

Ce qui est vérifié : l'isolation ne renvoie que les lignes de la personne ; l'effacement d'une
session ou d'un compte ne touche ni les autres personnes ni les lignes de précalcul ; aucune requête
ne peut vider une table ; lancé tel quel avec les valeurs d'exemple, le fichier n'efface rien.

À lancer depuis la racine du projet : python -m unittest tests.test_rgpd_effacement
"""
import re
import sqlite3
import unittest
from pathlib import Path

from data.courbes import ID_SESSION_PRECALCUL

FICHIER = Path(__file__).resolve().parent.parent / "sql" / "rgpd_isolation_effacement.sql"
PRECALCUL = ID_SESSION_PRECALCUL  # l'identifiant réellement utilisé par le précalcul de la carte et des courbes


def _sans_commentaires(texte):
    return "\n".join(ligne for ligne in texte.splitlines() if not ligne.strip().startswith("--"))


def _instructions(texte):
    """Instructions du fichier : commentaires retirés, espaces normalisés, sans les SET."""
    morceaux = [re.sub(r"\s+", " ", m.strip()) for m in _sans_commentaires(texte).split(";")]
    return [m for m in morceaux if m and not m.startswith("SET ")]


TEXTE = FICHIER.read_text(encoding="utf-8")
INSTRUCTIONS = _instructions(TEXTE)


def _une(debut):
    """L'unique instruction du fichier qui commence par `debut`."""
    trouvees = [i for i in INSTRUCTIONS if i.startswith(debut)]
    assert len(trouvees) == 1, f"{len(trouvees)} instruction(s) commencent par {debut!r}"
    return trouvees[0].replace("@id_session_rgpd", ":s").replace("@id_utilisateur_rgpd", ":u")


SELECT_SESSION = _une("SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul FROM Fact_Indicateur WHERE id_session")
SELECT_COMPTE = _une("SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul FROM Fact_Indicateur WHERE id_utilisateur")
DELETE_SESSION = _une("DELETE FROM Fact_Indicateur WHERE id_session")
DELETE_RESULTATS_COMPTE = _une("DELETE FROM Fact_Indicateur WHERE id_utilisateur")
DELETE_COMPTE = _une("DELETE FROM Utilisateur")
VERIFICATION = _une("SELECT (SELECT COUNT(*)")


def _valeur_par_defaut(nom):
    return re.search(rf"SET @{nom} = '([^']*)'", TEXTE).group(1)


def base():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE Utilisateur (id_utilisateur TEXT PRIMARY KEY, email TEXT);
        CREATE TABLE Fact_Indicateur (
            id_fait INTEGER PRIMARY KEY, id_session TEXT NOT NULL, id_utilisateur TEXT,
            indicateur TEXT, date_calcul TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    c.executemany("INSERT INTO Utilisateur VALUES (?, ?)", [("u1", "a@exemple.fr"), ("u2", "b@exemple.fr")])
    c.executemany("INSERT INTO Fact_Indicateur (id_session, id_utilisateur, indicateur) VALUES (?, ?, ?)", [
        ("visiteur-1", None, "gdd"), ("visiteur-1", None, "jours_gel"), ("visiteur-1", None, "stress_thermique"),
        ("visiteur-2", "u1", "gdd"), ("visiteur-2", "u1", "jours_gel"),
        ("visiteur-3", "u2", "gdd"),
        (PRECALCUL, None, "gdd"), (PRECALCUL, None, "jours_gel"),
    ])
    return c


def nb(c, ou="1 = 1", params=()):
    return c.execute(f"SELECT COUNT(*) FROM Fact_Indicateur WHERE {ou}", params).fetchone()[0]


def nb_comptes(c):
    return c.execute("SELECT COUNT(*) FROM Utilisateur").fetchone()[0]


class TestFichierSql(unittest.TestCase):
    def test_aucune_requete_ne_peut_vider_une_table(self):
        code = _sans_commentaires(TEXTE).upper()
        for interdit in ("DROP ", "TRUNCATE", "ALTER "):
            self.assertNotIn(interdit, code)
        suppressions = [i for i in INSTRUCTIONS if i.startswith("DELETE")]
        self.assertEqual(len(suppressions), 3)
        for suppression in suppressions:
            self.assertIn(" WHERE ", suppression, suppression)

    def test_les_suppressions_de_resultats_protegent_les_lignes_de_precalcul(self):
        for suppression in (DELETE_SESSION, DELETE_RESULTATS_COMPTE):
            self.assertIn("NOT LIKE 'precalcul%'", suppression)

    def test_le_garde_fou_couvre_l_identifiant_reel_des_precalculs(self):
        # Si quelqu'un renomme l'identifiant des précalculs, le garde-fou du fichier SQL ne les protège plus.
        self.assertTrue(PRECALCUL.startswith("precalcul"), PRECALCUL)


class TestIsolation(unittest.TestCase):
    def test_la_requete_session_ne_renvoie_que_la_session(self):
        lignes = base().execute(SELECT_SESSION, {"s": "visiteur-1"}).fetchall()
        self.assertEqual(len(lignes), 3)
        self.assertEqual({ligne[1] for ligne in lignes}, {"visiteur-1"})

    def test_la_requete_compte_ne_renvoie_que_le_compte(self):
        lignes = base().execute(SELECT_COMPTE, {"u": "u1"}).fetchall()
        self.assertEqual(len(lignes), 2)
        self.assertEqual({ligne[2] for ligne in lignes}, {"u1"})

    def test_une_session_inconnue_ne_renvoie_rien(self):
        self.assertEqual(base().execute(SELECT_SESSION, {"s": "inconnue"}).fetchall(), [])


class TestEffacement(unittest.TestCase):
    def test_effacer_une_session_ne_touche_pas_les_autres(self):
        c = base()
        c.execute(DELETE_SESSION, {"s": "visiteur-1"})
        self.assertEqual(nb(c, "id_session = ?", ("visiteur-1",)), 0)
        self.assertEqual(nb(c, "id_session = ?", ("visiteur-2",)), 2)
        self.assertEqual(nb(c, "id_session = ?", ("visiteur-3",)), 1)
        self.assertEqual(nb(c, "id_session = ?", (PRECALCUL,)), 2)
        self.assertEqual(nb_comptes(c), 2)

    def test_effacer_un_compte_supprime_ses_resultats_et_le_compte_seulement(self):
        c = base()
        c.execute(DELETE_RESULTATS_COMPTE, {"u": "u1"})
        c.execute(DELETE_COMPTE, {"u": "u1"})
        self.assertEqual(nb(c, "id_utilisateur = ?", ("u1",)), 0)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM Utilisateur WHERE id_utilisateur = 'u1'").fetchone()[0], 0)
        self.assertEqual(nb(c, "id_utilisateur = ?", ("u2",)), 1)
        self.assertEqual(nb_comptes(c), 1)
        self.assertEqual(nb(c, "id_session = ?", ("visiteur-1",)), 3)
        self.assertEqual(nb(c, "id_session = ?", (PRECALCUL,)), 2)

    def test_le_garde_fou_protege_les_lignes_de_precalcul(self):
        c = base()
        self.assertEqual(c.execute(DELETE_SESSION, {"s": PRECALCUL}).rowcount, 0)
        self.assertEqual(nb(c, "id_session = ?", (PRECALCUL,)), 2)
        self.assertEqual(nb(c), 8)

    def test_la_verification_passe_de_non_zero_a_zero(self):
        c = base()
        params = {"s": "visiteur-2", "u": "u1"}
        avant = c.execute(VERIFICATION, params).fetchone()
        self.assertEqual(avant, (2, 2, 1))
        c.execute(DELETE_SESSION, params)
        c.execute(DELETE_RESULTATS_COMPTE, params)
        c.execute(DELETE_COMPTE, params)
        self.assertEqual(c.execute(VERIFICATION, params).fetchone(), (0, 0, 0))

    def test_le_fichier_lance_tel_quel_n_efface_rien(self):
        c = base()
        params = {"s": _valeur_par_defaut("id_session_rgpd"), "u": _valeur_par_defaut("id_utilisateur_rgpd")}
        for suppression in (DELETE_SESSION, DELETE_RESULTATS_COMPTE, DELETE_COMPTE):
            c.execute(suppression, params)
        self.assertEqual(nb(c), 8)
        self.assertEqual(nb_comptes(c), 2)


if __name__ == "__main__":
    unittest.main()
