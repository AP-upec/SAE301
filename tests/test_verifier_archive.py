"""
Tests du contrôle de l'archive (scripts/verifier_archive.py).
Lancer, depuis la racine du projet :   python -m tests.test_verifier_archive

Les « secrets » de ces tests sont fabriqués morceau par morceau : ce fichier ne contient donc aucun mot de passe écrit
en clair. Le cas qui a posé problème au sprint 1 est le dernier : un zip fait à la main avec TOUT le dossier, .env compris.
"""
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from data.executeur_tests import lancer
from scripts.verifier_archive import (controler_archive, controler_depot, fabriquer_archive, valeurs_secretes_locales)

NOM_MDP = "DB_" + "PASSWORD"
VRAI_MDP = "Zq7-" + "vraiMotDePasse" + "-91"              # la valeur du .env local de ces tests
ADRESSE = "https://exemple.alwaysdata.net"
FICHIERS_DE_BASE = {"app.py": "print(1)\n", "docs/url-site.txt": ADRESSE, "docs/REVUE-SPRINT-2.md": "Revue"}


def faire_zip(dossier, fichiers, nom="archive.zip"):
    chemin = Path(dossier) / nom
    with zipfile.ZipFile(chemin, "w") as z:
        for chemin_interne, contenu in fichiers.items():
            z.writestr(chemin_interne, contenu)
    return chemin


def archive_avec(fichiers, racine=None, **options):
    """Contrôle une archive contenant les fichiers de base plus `fichiers`."""
    with tempfile.TemporaryDirectory() as tmp:
        zip_ = faire_zip(tmp, {**FICHIERS_DE_BASE, **fichiers})
        return controler_archive(zip_, racine, **options)[0]


def racine_avec_env(dossier):
    (Path(dossier) / ".env").write_text(f"DB_USER=sae\n{NOM_MDP}={VRAI_MDP}\nSECRET_KEY=\n", encoding="utf-8")
    return dossier


def depot_git(dossier, fichiers):
    def g(*a):
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=dossier, check=True, capture_output=True)
    g("init", "-q")
    g("symbolic-ref", "HEAD", "refs/heads/main")
    for nom, contenu in fichiers.items():
        chemin = Path(dossier) / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(contenu, encoding="utf-8")
        g("add", "-f", nom)
    g("commit", "-q", "-m", "essai")
    return g


def test_une_archive_propre_ne_signale_rien():
    assert archive_avec({}) == []


def test_un_fichier_env_dans_l_archive_est_signale_meme_dans_un_sous_dossier():
    p = archive_avec({".env": "DB_USER=sae\n", "projet/.env": "x"})
    assert [x for x in p if x.startswith("SECRET")] == [
        "SECRET   fichier d'environnement dans l'archive : .env",
        "SECRET   fichier d'environnement dans l'archive : projet/.env"], p


def test_les_fichiers_d_exemple_sont_admis():
    assert archive_avec({".env.example": f"{NOM_MDP}=mot_de_passe\nSECRET_KEY=\n", ".env.example.txt": "DB_HOST=\n"}) == []


def test_le_dossier_git_est_signale():
    p = archive_avec({".git/HEAD": "ref: refs/heads/main\n"})
    assert len(p) == 1 and p[0].startswith("HISTORIQUE") and "--historique" in p[0], p


def test_cache_et_fichiers_inutiles_sont_signales():
    p = archive_avec({"cache/serie.json": "[]", "desktop.ini": "", "docs/~$revue.docx": "", "venv/x.py": ""})
    assert [x.split()[0] for x in p] == ["INUTILE"] * 4, p


def test_une_cle_privee_est_signalee():
    p = archive_avec({"cle.pem": "-----", "id_rsa": "-----"})
    assert [x.split()[0] for x in p] == ["SECRET", "SECRET"], p


def test_le_vrai_mot_de_passe_du_env_local_est_cherche_dans_toute_l_archive_sans_etre_affiche():
    with tempfile.TemporaryDirectory() as racine:
        racine_avec_env(racine)
        p = archive_avec({"docs/notes.md": f"le mot de passe est {VRAI_MDP}\n", "data/ok.py": "x = 1\n"}, racine)
    assert any(x == f"SECRET   la valeur de {NOM_MDP} de ton .env local se trouve dans docs/notes.md" for x in p), p
    assert not any(VRAI_MDP in x for x in p), "la valeur ne doit jamais être affichée"
    assert not any("data/ok.py" in x for x in p)


def test_les_valeurs_factices_du_env_local_ne_sont_pas_cherchees():
    with tempfile.TemporaryDirectory() as racine:
        (Path(racine) / ".env").write_text(f"{NOM_MDP}=mot_de_passe\nSECRET_KEY=\nDB_USER=sae-301\nAPI_KEY=abc\n", encoding="utf-8")
        assert valeurs_secretes_locales(racine) == {}, "factice, vide ou trop court : rien à chercher"


def test_un_secret_ecrit_en_clair_est_signale_mais_pas_une_lecture_d_environnement():
    code_mauvais = f'{NOM_MDP} = "{"azerty" + "123"}"\n'
    code_bon = f'motdepasse = os.getenv("{NOM_MDP}")\n'
    p = archive_avec({"config_mauvais.py": code_mauvais, "config_bon.py": code_bon})
    assert len(p) == 1 and p[0].startswith("SECRET   valeur écrite en clair dans config_mauvais.py, ligne 1"), p
    assert "azerty" not in p[0], "la valeur ne doit pas être affichée"


def test_une_variable_ou_un_appel_de_fonction_n_est_pas_un_secret():
    # config.py du projet : SECRET_KEY = lire_cle_secrete()  ->  un appel, pas une valeur écrite en clair
    code = f"SECRET_KEY = lire_cle_secrete()\n{NOM_MDP} = mot_de_passe_lu\nclasse.cle = jeton_actuel\n"
    assert archive_avec({"config.py": code}) == []
    # même écrit dans un document (le .py ne s'applique pas), un appel de fonction n'est pas une valeur
    assert archive_avec({"docs/notes.md": "Dans la configuration : SECRET_KEY = lire_cle_secrete()\n"}) == []
    # mais dans un fichier d'environnement ou de texte, une valeur sans guillemets est bien une valeur
    p = archive_avec({"docs/notes.txt": f"{NOM_MDP}=azerty123\n"})
    assert len(p) == 1 and p[0].startswith("SECRET   valeur écrite en clair dans docs/notes.txt"), p


def test_un_fichier_cite_absent_de_l_archive_est_signale():
    p = archive_avec({"docs/LISEZ-MOI.md": "Voir `data/calcul.py` et `data/absent.py`.\n", "data/calcul.py": "x = 1\n"})
    assert p == ["CITÉ     docs/LISEZ-MOI.md cite « data/absent.py », absent de l'archive"], p


def test_utm_est_trouve_dans_les_liens_caches_d_un_docx():
    xml = '<w:hyperlink r:id="x" Target="https://site.fr/?utm_source=ia"/>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/_rels/document.xml.rels", xml)
    p = archive_avec({"docs/journal.docx": buffer.getvalue()})
    assert p == ["UTM      « utm_ » trouvé dans docs/journal.docx"], p


def test_l_adresse_et_la_revue_sont_exigees_pour_l_archive_a_deposer():
    with tempfile.TemporaryDirectory() as tmp:
        zip_ = faire_zip(tmp, {"app.py": "print(1)\n", "docs/url-site.txt": "pas d'adresse ici"})
        p, _ = controler_archive(zip_)
        assert [x.split()[0] for x in p] == ["ADRESSE", "REVUE"], p
        p, _ = controler_archive(zip_, exiger_adresse_et_revue=False)
        assert p == []


def test_le_controle_du_depot_signale_un_env_suivi_par_git_et_ignore_les_exemples():
    with tempfile.TemporaryDirectory() as dossier:
        depot_git(dossier, {"a.py": "x = 1\n", ".env": "DB_USER=sae\n", ".env.example": f"{NOM_MDP}=mot_de_passe\n"})
        problemes, nombre = controler_depot(Path(dossier))
    assert nombre == 3 and problemes == ["SECRET   fichier d'environnement suivi par Git : .env"], problemes


def test_fabriquer_l_archive_n_y_met_jamais_le_env_non_suivi():
    with tempfile.TemporaryDirectory() as dossier, tempfile.TemporaryDirectory() as sortie:
        depot_git(dossier, {"a.py": "x = 1\n", ".gitignore": ".env\n", **{n: c for n, c in FICHIERS_DE_BASE.items()}})
        racine_avec_env(dossier)                                        # .env présent dans le dossier, ignoré par Git
        zip_ = Path(sortie) / "sprint2.zip"
        avertissements = fabriquer_archive(zip_, Path(dossier))
        with zipfile.ZipFile(zip_) as z:
            noms = set(z.namelist())
        problemes, _ = controler_archive(zip_, Path(dossier))
    assert ".env" not in noms and {"a.py", ".gitignore", "app.py"} <= noms, noms
    assert avertissements == [] and problemes == [], (avertissements, problemes)


def test_fabriquer_avertit_d_une_modification_non_enregistree_et_d_une_autre_branche():
    with tempfile.TemporaryDirectory() as dossier, tempfile.TemporaryDirectory() as sortie:
        g = depot_git(dossier, {"a.py": "x = 1\n"})
        g("checkout", "-q", "-b", "autre")
        (Path(dossier) / "a.py").write_text("x = 2\n", encoding="utf-8")
        avertissements = fabriquer_archive(Path(sortie) / "s.zip", Path(dossier))
        with zipfile.ZipFile(Path(sortie) / "s.zip") as z:
            contenu = z.read("a.py").decode()
    assert [a.split()[0] for a in avertissements] == ["BRANCHE", "COMMIT"], avertissements
    # strip() : sous Windows, Git peut écrire les fins de ligne en \r\n dans l'archive ; seul le texte compte ici
    assert contenu.strip() == "x = 1", "la modification non enregistrée n'est pas dans l'archive"


def test_un_zip_fait_a_la_main_avec_tout_le_dossier_est_refuse():
    # Le cas du sprint 1 : on zippe le dossier du projet, .env compris, et .gitignore n'y peut rien.
    with tempfile.TemporaryDirectory() as dossier, tempfile.TemporaryDirectory() as sortie:
        racine_avec_env(dossier)
        (Path(dossier) / "app.py").write_text("print(1)\n", encoding="utf-8")
        contenu = {n: (Path(dossier) / n).read_text(encoding="utf-8") for n in (".env", "app.py")}
        zip_ = faire_zip(sortie, {**FICHIERS_DE_BASE, **contenu})
        problemes, _ = controler_archive(zip_, Path(dossier))
    assert "SECRET   fichier d'environnement dans l'archive : .env" in problemes, problemes
    assert f"SECRET   la valeur de {NOM_MDP} de ton .env local se trouve dans .env" in problemes, problemes


# --- Les zip rangés DANS l'archive (consigne du retour J3 : « y compris dans les archives qu'elle contient ») ---------
def zip_en_octets(fichiers):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, contenu in fichiers.items():
            z.writestr(nom, contenu)
    return tampon.getvalue()


def test_un_env_range_dans_un_zip_de_l_archive_est_signale():
    interieur = zip_en_octets({".env": f"{NOM_MDP}={VRAI_MDP}\n", "app.py": "print(1)\n"})
    p = archive_avec({"sauvegarde/ancien.zip": interieur})
    assert "SECRET   fichier d'environnement dans l'archive : sauvegarde/ancien.zip/.env" in p, p
    assert not any(VRAI_MDP in x for x in p), "un secret ne doit jamais être affiché"


def test_un_zip_dans_un_zip_dans_un_zip_est_ouvert_aussi():
    niveau_3 = zip_en_octets({"projet/.env": "DB_USER=sae\n"})
    niveau_2 = zip_en_octets({"b.zip": niveau_3})
    p = archive_avec({"a.zip": niveau_2})
    assert "SECRET   fichier d'environnement dans l'archive : a.zip/b.zip/projet/.env" in p, p


def test_le_vrai_mot_de_passe_du_env_local_est_cherche_aussi_dans_les_zip_de_l_archive():
    interieur = zip_en_octets({"notes.txt": f"le mot de passe est {VRAI_MDP}\n"})
    with tempfile.TemporaryDirectory() as racine:
        racine_avec_env(racine)
        p = archive_avec({"vieux.zip": interieur}, racine)
    assert f"SECRET   la valeur de {NOM_MDP} de ton .env local se trouve dans vieux.zip/notes.txt" in p, p
    assert not any(VRAI_MDP in x for x in p)


def test_un_secret_ecrit_en_clair_dans_un_zip_de_l_archive_est_signale():
    interieur = zip_en_octets({"notes.txt": f"{NOM_MDP}={VRAI_MDP}\n"})
    p = archive_avec({"vieux.zip": interieur})
    assert any(x.startswith("SECRET   valeur écrite en clair dans vieux.zip/notes.txt") for x in p), p


def test_un_zip_propre_dans_l_archive_ne_signale_rien_et_ne_change_pas_le_nombre_de_fichiers():
    interieur = zip_en_octets({"donnees.csv": "a;b\n1;2\n"})
    with tempfile.TemporaryDirectory() as tmp:
        zip_ = faire_zip(tmp, {**FICHIERS_DE_BASE, "donnees.zip": interieur})
        problemes, nombre = controler_archive(zip_)
    assert problemes == [] and nombre == len(FICHIERS_DE_BASE) + 1, (problemes, nombre)


def test_un_fichier_cite_qui_n_est_que_dans_un_zip_compte_comme_absent():
    interieur = zip_en_octets({"calcul.py": "x = 1\n"})
    p = archive_avec({"docs/notes.md": "Voir calcul.py\n", "ancien.zip": interieur})
    assert "CITÉ     docs/notes.md cite « calcul.py », absent de l'archive" in p, p


def test_une_archive_que_le_script_ne_sait_pas_ouvrir_est_signalee():
    p = archive_avec({"sauvegarde.7z": b"7z\xbc\xaf\x27\x1c", "vieux.tar.gz": b"\x1f\x8b", "faux.zip": b"pas un zip"})
    assert any(x.startswith("ARCHIVE  « sauvegarde.7z »") for x in p), p
    assert any(x.startswith("ARCHIVE  « vieux.tar.gz »") for x in p), p
    assert any(x.startswith("ARCHIVE  « faux.zip » ne s'ouvre pas") for x in p), p


def test_un_zip_trop_profondement_range_est_signale_au_lieu_de_continuer():
    contenu = zip_en_octets({"fin.txt": "rien\n"})
    for nom in ("e.zip", "d.zip", "c.zip", "b.zip"):
        contenu = zip_en_octets({nom: contenu})
    p = archive_avec({"a.zip": contenu})
    assert any(x.startswith("ARCHIVE  « a.zip/b.zip/c.zip/d.zip") and "trop profondément" in x for x in p), p


if __name__ == "__main__":
    sys.exit(lancer(globals()))
