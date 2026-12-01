"""
Tests de chaine.py — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

Lancer :   python test_chaine.py        (ou, depuis la racine de l'appli : python data/test_chaine.py)
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = au moins un échec).

Ces tests n'ont pas besoin de la base : les seuils viennent de DimsTest et l'enregistrement est remplacé
par une fonction qui note ce qu'on lui demande d'enregistrer. Ils vérifient les VALEURS calculées
(écrites à la main ci-dessous) et ce qui part vers Fact_Indicateur.

Série commune aux tests (Reims, vigne, horizon 2050 = 2041-2050), trois jours de l'année 2049 :
  10 avril : t_min -3.0, t_max 5.0   -> gel (-3.0 < -2) ; t_moy 1.0 donc GDD 0
  11 avril : t_min -2.0, t_max 8.0   -> PAS de gel (-2.0 n'est pas < -2, inégalité stricte) ; GDD 0
  15 juillet : t_min 20.0, t_max 36.0 -> t_moy 28.0, GDD = 28 - 10 = 18.0 ; 36 > 35 donc 1 jour de stress
  jours_gel = 1.0 (a_risque : 1 <= 3) ; gdd = 18.0 (non_viable : 18 / 1300 < 0.9) ; stress_thermique = 1.0 (viable : <= 5)
  viabilité = le pire verdict des quatre = non_viable
"""
import sys

from chaine import calculer_et_enregistrer
from executeur_tests import lancer
from test_calcul_indicateurs import DIMS, MODELE, jour

SERIE = [
    jour("2049-04-10", t_min=-3.0, t_max=5.0),
    jour("2049-04-11", t_min=-2.0, t_max=8.0),
    jour("2049-07-15", t_min=20.0, t_max=36.0),
]


class Enregistreur:
    """Remplace models.db.enregistrer_fact_indicateur : garde en mémoire chaque demande."""
    def __init__(self):
        self.lignes = []

    def __call__(self, **champs):
        self.lignes.append(champs)


def lancer_chaine(serie=SERIE, culture="vigne", id_session="a" * 32, id_utilisateur=None, enregistrer=None):
    enregistreur = enregistrer or Enregistreur()
    resultats = calculer_et_enregistrer(serie, culture, "2050", MODELE, id_session, id_utilisateur,
                                        dims=DIMS, enregistrer=enregistreur)
    return resultats, enregistreur


# Écrit en dur (la liste du contrat), et non importé de chaine.py : sinon un oubli dans chaine.py passerait inaperçu.
LES_CINQ = ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique", "viabilite")


def test_les_cinq_indicateurs_sont_calcules_et_enregistres():
    resultats, enregistreur = lancer_chaine()
    assert tuple(resultats) == LES_CINQ, f"indicateurs renvoyés : {tuple(resultats)}"
    assert [ligne["indicateur"] for ligne in enregistreur.lignes] == list(LES_CINQ), \
        f"lignes enregistrées : {[ligne['indicateur'] for ligne in enregistreur.lignes]}"
    assert all("erreur" not in r for r in resultats.values()), resultats


def test_jours_gel_ligne_enregistree_exacte():
    _, enregistreur = lancer_chaine()
    attendu = {
        "id_session": "a" * 32, "id_utilisateur": None, "code_insee": "51454", "code_culture": "vigne",
        "nom_modele": "MRI_AGCM3_2_S", "horizon": "2050", "indicateur": "jours_gel",
        "valeur": 1.0, "unite": "jours", "verdict": "a_risque", "nb_annees": 1, "nb_jours_ignores": 0,
    }
    obtenu = enregistreur.lignes[0]
    assert obtenu == attendu, f"attendu {attendu}, obtenu {obtenu}"


def test_gdd_et_stress_valeurs_calculees_a_la_main():
    resultats, _ = lancer_chaine()
    assert resultats["gdd"]["valeur"] == 18.0 and resultats["gdd"]["verdict"] == "non_viable", resultats["gdd"]
    assert resultats["gdd"]["unite"] == "°C·j", resultats["gdd"]
    assert resultats["stress_thermique"]["valeur"] == 1.0 and resultats["stress_thermique"]["verdict"] == "viable", \
        resultats["stress_thermique"]


def test_viabilite_prend_le_pire_verdict():
    resultats, enregistreur = lancer_chaine()
    assert resultats["viabilite"]["verdict"] == "non_viable", resultats["viabilite"]
    ligne = enregistreur.lignes[-1]
    assert ligne["indicateur"] == "viabilite" and ligne["verdict"] == "non_viable" and ligne["valeur"] is None, ligne


def test_ce_qui_est_enregistre_est_ce_qui_est_renvoye():
    resultats, enregistreur = lancer_chaine()
    for ligne in enregistreur.lignes:
        renvoye = resultats[ligne["indicateur"]]
        assert ligne["valeur"] == renvoye["valeur"] and ligne["verdict"] == renvoye["verdict"], (ligne, renvoye)
        assert ligne["nb_annees"] == renvoye["nb_annees"] and ligne["unite"] == renvoye["unite"], (ligne, renvoye)


def test_l_identifiant_utilisateur_est_transmis():
    _, enregistreur = lancer_chaine(id_utilisateur="utilisateur-42")
    assert {ligne["id_utilisateur"] for ligne in enregistreur.lignes} == {"utilisateur-42"}


def test_un_resultat_en_erreur_n_est_pas_enregistre():
    resultats, enregistreur = lancer_chaine(culture="banane")
    assert all(r.get("erreur") == "CULTURE_INCONNUE" for r in resultats.values()), resultats
    assert enregistreur.lignes == [], f"rien ne doit être enregistré : {enregistreur.lignes}"


def test_identifiant_de_session_vide_n_enregistre_rien():
    resultats, enregistreur = lancer_chaine(id_session="")
    assert all(r.get("erreur") == "IDENTITE_MANQUANTE" for r in resultats.values()), resultats
    assert enregistreur.lignes == []


def test_une_serie_vide_n_enregistre_rien():
    resultats, enregistreur = lancer_chaine(serie=[])
    assert all(r.get("erreur") == "SERIE_VIDE" for r in resultats.values()), resultats
    assert enregistreur.lignes == []


def test_un_echec_d_enregistrement_remonte_a_l_appelant():
    def enregistrer_qui_echoue(**champs):
        raise RuntimeError("base indisponible")
    try:
        lancer_chaine(enregistrer=enregistrer_qui_echoue)
    except RuntimeError as e:
        assert "base indisponible" in str(e)
    else:
        raise AssertionError("l'échec d'enregistrement a été avalé en silence")


def test_un_seul_indicateur_demande():
    enregistreur = Enregistreur()
    resultats = calculer_et_enregistrer(SERIE, "vigne", "2050", MODELE, "b" * 32, dims=DIMS,
                                        enregistrer=enregistreur, indicateurs=("jours_gel",))
    assert list(resultats) == ["jours_gel"] and len(enregistreur.lignes) == 1 and resultats["jours_gel"]["valeur"] == 1.0


if __name__ == "__main__":
    print("Tests de chaine.py\n")
    sys.exit(lancer(globals()))
