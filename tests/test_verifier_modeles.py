"""
Tests du script de vérification des 2 modèles (scripts/verifier_modeles.py).
Lancer, depuis la racine du projet :   python -m tests.test_verifier_modeles

Pas de réseau, pas de base : l'API est simulée.
"""
import sys
from datetime import date, timedelta

from data.executeur_tests import lancer
from models.client_api import ClientAPIErreur, HORIZONS
from scripts.verifier_modeles import lire_communes_du_script, resume, verifier, verifier_serie


def serie_complete(horizon):
    """Un jour par date de l'horizon, toutes les valeurs présentes."""
    debut, fin = (date.fromisoformat(d) for d in HORIZONS[horizon])
    return [{"code_insee": "51454", "date": (debut + timedelta(days=n)).isoformat(),
             "t_min": 5.0, "t_max": 15.0, "t_moy": 10.0, "precip": 1.0}
            for n in range((fin - debut).days + 1)]


SERIES = {horizon: serie_complete(horizon) for horizon in HORIZONS}      # calculées une seule fois
COMMUNES = [("51454", "Reims", 49.2583, 4.0317), ("31555", "Toulouse", 43.6, 1.44)]


def copie_avec_precip_manquante(serie, pourcentage, champ="precip"):
    """Met `champ` (precip par défaut) à None sur `pourcentage` % des jours de la fenêtre avril-octobre."""
    fenetre = [i for i, ligne in enumerate(serie) if 4 <= int(ligne["date"][5:7]) <= 10]
    choisis = set(fenetre[:int(len(fenetre) * pourcentage / 100)])
    return [{**ligne, champ: None} if i in choisis else dict(ligne) for i, ligne in enumerate(serie)]


def test_les_communes_sont_lues_dans_le_script_sql():
    communes = lire_communes_du_script()
    assert len(communes) == 10, communes
    assert ("51454", "Reims", 49.2583, 4.0317) in communes
    assert "05023" in [code for code, *_ in communes], "les codes qui commencent par 0 doivent rester du texte"


def test_une_serie_complete_est_ok():
    resultat = verifier_serie(SERIES["2050"], "2050")
    assert resultat["statut"] == "OK" and resultat["pct_inutilisables"] == 0.0
    assert resultat["nb_jours"] == resultat["nb_attendus"] == 3652          # 2041-2050 : 10 ans, 3 bissextiles


def test_des_jours_manquants_donnent_a_verifier():
    resultat = verifier_serie(SERIES["2050"][:-5], "2050")
    assert resultat["statut"] == "A VERIFIER" and "5 jour(s) manquant(s)" in resultat["raison"]


def test_moins_de_50_pct_de_valeurs_manquantes_reste_ok_et_le_pourcentage_est_affiche():
    resultat = verifier_serie(copie_avec_precip_manquante(SERIES["2050"], 10), "2050")
    assert resultat["statut"] == "OK" and resultat["pct_inutilisables"] == 10.0, resultat


def test_plus_de_50_pct_de_valeurs_manquantes_donne_a_verifier():
    resultat = verifier_serie(copie_avec_precip_manquante(SERIES["2050"], 60), "2050")
    assert resultat["statut"] == "A VERIFIER" and "50 %" in resultat["raison"], resultat


def test_une_temperature_manquante_compte_comme_un_jour_inutilisable():
    for champ in ("t_min", "t_max"):
        resultat = verifier_serie(copie_avec_precip_manquante(SERIES["2050"], 60, champ), "2050")
        assert resultat["statut"] == "A VERIFIER", (champ, resultat)


def test_une_serie_vide_donne_a_verifier():
    resultat = verifier_serie([], "2050")
    assert resultat["statut"] == "A VERIFIER" and "série vide" in resultat["raison"]


def lancer_verification(obtenir_serie, modeles=("MRI_AGCM3_2_S", "CMCC_CM2_VHR4")):
    messages = []
    lignes = verifier(COMMUNES, list(modeles), obtenir_serie, ClientAPIErreur,
                      attendre=lambda s: None, pause_s=70, afficher=messages.append)
    return lignes, messages


def test_tout_va_bien_une_ligne_par_commune_modele_et_horizon():
    lignes, _ = lancer_verification(lambda code, modele, horizon: SERIES[horizon])
    assert len(lignes) == 2 * 2 * 4                                         # 2 communes x 2 modèles x 4 horizons
    assert {ligne["statut"] for ligne in lignes} == {"OK"}


def test_un_modele_en_echec_n_arrete_pas_les_autres_lignes_et_le_resume_le_dit():
    def obtenir_serie(code, modele, horizon):
        if modele == "CMCC_CM2_VHR4" and code == "31555":
            raise ClientAPIErreur("indisponible", "HTTP 500")
        return SERIES[horizon]

    lignes, _ = lancer_verification(obtenir_serie)
    echecs = [ligne for ligne in lignes if ligne["statut"] == "ECHEC"]
    assert len(echecs) == 4 and {ligne["nom"] for ligne in echecs} == {"Toulouse"}
    assert len(lignes) == 16, "les autres lignes doivent avoir été demandées"
    texte = resume(lignes, ["MRI_AGCM3_2_S", "CMCC_CM2_VHR4"])
    assert "MRI_AGCM3_2_S : 8 OK sur 8" in texte and "CMCC_CM2_VHR4 : 4 OK sur 8" in texte, texte
    assert "ECHEC - Toulouse" in texte
    assert "série non reçue" in texte and "autre réseau" not in texte, "un HTTP 500 n'est pas une limite de l'API"


def test_le_resume_explique_une_limite_de_la_journee_de_l_api():
    def obtenir_serie(code, modele, horizon):
        raise ClientAPIErreur("Trop de demandes.", "HTTP 429 (Retry-After 52899 s)")

    lignes, _ = lancer_verification(obtenir_serie)
    texte = resume(lignes, ["MRI_AGCM3_2_S", "CMCC_CM2_VHR4"])
    assert "MRI_AGCM3_2_S : 0 OK sur 8" in texte and "14 h 41 min" in texte and "autre réseau" in texte, texte


def test_une_limite_429_fait_une_pause_puis_reessaie():
    essais = {"n": 0}

    def obtenir_serie(code, modele, horizon):
        essais["n"] += 1
        if essais["n"] == 1:
            raise ClientAPIErreur("trop de demandes", "HTTP 429")
        return SERIES[horizon]

    pauses = []
    lignes = verifier(COMMUNES[:1], ["MRI_AGCM3_2_S"], obtenir_serie, ClientAPIErreur,
                      attendre=pauses.append, pause_s=70, afficher=lambda m: None)
    assert pauses == [70] and {ligne["statut"] for ligne in lignes} == {"OK"}


if __name__ == "__main__":
    print("Tests du script de vérification des modèles\n")
    sys.exit(lancer(globals()))
