"""
Tests des comptes utilisateurs — SAÉ 3.01 « Climat & Cultures » (pôle DATA, Arthy)

Lancer :   python test_comptes.py        (ou, depuis la racine : python data/test_comptes.py)
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = au moins un échec).

Pas besoin de MySQL : une base SQLite en mémoire reproduit la table Utilisateur (sql/ajout_utilisateur.sql)
et une version réduite de Fact_Indicateur. Ce qui est vérifié : le mot de passe n'est jamais lisible en base,
les entrées invalides sont refusées, la connexion ne révèle pas ce qui est faux, et la suppression d'un compte
coupe le lien avec ses résultats sans détruire ceux des autres.
"""
import re
import sqlite3
import sys

from comptes import ComptesBase, CompteErreur
from executeur_tests import lancer

EMAIL = "arthy@exemple.fr"
MDP = "un-bon-mot-de-passe"


def base_de_test():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE Utilisateur (id_utilisateur VARCHAR(50) PRIMARY KEY, email VARCHAR(254) NOT NULL UNIQUE,
            mot_de_passe_hash VARCHAR(255) NOT NULL, date_creation DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            consentement_le DATETIME NOT NULL);
        CREATE TABLE Fact_Indicateur (id_fait INTEGER PRIMARY KEY, id_utilisateur VARCHAR(50), indicateur TEXT);
    """)
    return c


def refuse(fonction, code_attendu):
    try:
        fonction()
    except CompteErreur as erreur:
        assert erreur.code == code_attendu, f"code {erreur.code} au lieu de {code_attendu}"
        assert erreur.message, "le message utilisateur ne doit pas être vide"
        return
    raise AssertionError(f"{code_attendu} attendu, aucune erreur levée")


def nb_utilisateurs(c):
    return c.execute("SELECT COUNT(*) FROM Utilisateur").fetchone()[0]


# --- Création -----------------------------------------------------------------------------
def test_creation_renvoie_un_identifiant_aleatoire_sans_lien_avec_l_email():
    c = base_de_test()
    id1 = ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    id2 = ComptesBase(c).creer_utilisateur("autre@exemple.fr", MDP, True)
    assert re.fullmatch(r"[0-9a-f]{32}", id1) and id1 != id2
    assert "arthy" not in id1 and nb_utilisateurs(c) == 2


def test_le_mot_de_passe_n_est_jamais_ecrit_en_clair():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    ligne = c.execute("SELECT * FROM Utilisateur").fetchone()
    assert all(MDP not in str(valeur) for valeur in ligne), "le mot de passe apparaît dans la base !"
    hash_ = c.execute("SELECT mot_de_passe_hash FROM Utilisateur").fetchone()[0]
    assert hash_ != MDP and hash_.startswith(("scrypt:", "pbkdf2:")), hash_[:12]


def test_deux_comptes_avec_le_meme_mot_de_passe_ont_des_empreintes_differentes():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur("a@exemple.fr", MDP, True)
    ComptesBase(c).creer_utilisateur("b@exemple.fr", MDP, True)
    hashes = [h for (h,) in c.execute("SELECT mot_de_passe_hash FROM Utilisateur")]
    assert len(set(hashes)) == 2, "même empreinte : le sel ne fonctionne pas"


def test_email_normalise_et_doublon_refuse_meme_avec_une_autre_casse():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur("  Arthy@Exemple.FR ", MDP, True)
    assert c.execute("SELECT email FROM Utilisateur").fetchone()[0] == EMAIL
    refuse(lambda: ComptesBase(c).creer_utilisateur("ARTHY@exemple.fr", MDP, True), "EMAIL_DEJA_UTILISE")
    assert nb_utilisateurs(c) == 1


def test_entrees_invalides_refusees_et_rien_n_est_ecrit():
    c = base_de_test()
    d = ComptesBase(c)
    refuse(lambda: d.creer_utilisateur("pas-un-email", MDP, True), "EMAIL_INVALIDE")
    refuse(lambda: d.creer_utilisateur("", MDP, True), "EMAIL_INVALIDE")
    refuse(lambda: d.creer_utilisateur(None, MDP, True), "EMAIL_INVALIDE")
    refuse(lambda: d.creer_utilisateur(EMAIL, "court", True), "MOT_DE_PASSE_INVALIDE")
    refuse(lambda: d.creer_utilisateur(EMAIL, "x" * 129, True), "MOT_DE_PASSE_INVALIDE")
    refuse(lambda: d.creer_utilisateur(EMAIL, None, True), "MOT_DE_PASSE_INVALIDE")
    assert nb_utilisateurs(c) == 0


def test_consentement_obligatoire():
    c = base_de_test()
    refuse(lambda: ComptesBase(c).creer_utilisateur(EMAIL, MDP, False), "CONSENTEMENT_REQUIS")
    refuse(lambda: ComptesBase(c).creer_utilisateur(EMAIL, MDP, "oui"), "CONSENTEMENT_REQUIS")
    assert nb_utilisateurs(c) == 0
    ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    assert c.execute("SELECT consentement_le FROM Utilisateur").fetchone()[0] is not None


# --- Connexion ----------------------------------------------------------------------------
def test_connexion_correcte_renvoie_l_identifiant():
    c = base_de_test()
    id_utilisateur = ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    assert ComptesBase(c).verifier_connexion(EMAIL, MDP) == id_utilisateur
    assert ComptesBase(c).verifier_connexion("  ARTHY@exemple.fr ", MDP) == id_utilisateur


def test_connexion_refusee_sans_dire_ce_qui_est_faux():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    d = ComptesBase(c)
    assert d.verifier_connexion(EMAIL, "mauvais-mot-de-passe") is None
    assert d.verifier_connexion("inconnu@exemple.fr", MDP) is None
    assert d.verifier_connexion(EMAIL, "") is None and d.verifier_connexion(EMAIL, None) is None
    assert d.verifier_connexion(EMAIL, "x" * 5000) is None


def test_injection_sql_sans_effet():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    d = ComptesBase(c)
    assert d.verifier_connexion("' OR '1'='1", "' OR '1'='1") is None
    assert d.verifier_connexion("x@y.fr'; DROP TABLE Utilisateur; --", MDP) is None
    assert nb_utilisateurs(c) == 1, "la table a été modifiée"


def test_lire_utilisateur_ne_montre_jamais_l_empreinte():
    c = base_de_test()
    id_utilisateur = ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    profil = ComptesBase(c).lire_utilisateur(id_utilisateur)
    assert profil["email"] == EMAIL and "mot_de_passe_hash" not in profil
    assert ComptesBase(c).lire_utilisateur("inconnu") is None


# --- Suppression (droit à l'effacement) ---------------------------------------------------
def test_suppression_efface_les_resultats_du_compte_sans_toucher_ceux_des_autres():
    c = base_de_test()
    moi = ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    autre = ComptesBase(c).creer_utilisateur("autre@exemple.fr", MDP, True)
    c.executemany("INSERT INTO Fact_Indicateur (id_utilisateur, indicateur) VALUES (?, ?)",
                  [(moi, "gdd"), (moi, "jours_gel"), (autre, "gdd"), (None, "gdd")])
    assert ComptesBase(c).supprimer_utilisateur(moi) is True
    assert ComptesBase(c).lire_utilisateur(moi) is None and ComptesBase(c).verifier_connexion(EMAIL, MDP) is None
    assert c.execute("SELECT COUNT(*) FROM Fact_Indicateur WHERE id_utilisateur = ?", (moi,)).fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM Fact_Indicateur").fetchone()[0] == 2, "ses 2 résultats sont effacés, les 2 autres restent"
    assert c.execute("SELECT COUNT(*) FROM Fact_Indicateur WHERE id_utilisateur = ?", (autre,)).fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM Fact_Indicateur WHERE id_utilisateur IS NULL").fetchone()[0] == 1, "les lignes sans compte (précalcul) restent"
    assert nb_utilisateurs(c) == 1


def test_suppression_d_un_compte_inconnu_renvoie_faux():
    c = base_de_test()
    ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    assert ComptesBase(c).supprimer_utilisateur("inconnu") is False and nb_utilisateurs(c) == 1


def test_on_peut_se_reinscrire_apres_suppression():
    c = base_de_test()
    ancien = ComptesBase(c).creer_utilisateur(EMAIL, MDP, True)
    ComptesBase(c).supprimer_utilisateur(ancien)
    nouveau = ComptesBase(c).creer_utilisateur(EMAIL, "nouveau-mot-de-passe", True)
    assert nouveau != ancien and ComptesBase(c).verifier_connexion(EMAIL, "nouveau-mot-de-passe") == nouveau


if __name__ == "__main__":
    sys.exit(lancer(globals()))
