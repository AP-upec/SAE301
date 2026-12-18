"""
Tests du script de diagnostic des cultures (scripts/diagnostic_cultures.py).
Lancer, depuis la racine du projet :   python -m tests.test_diagnostic_cultures

Pas de réseau, pas de base : l'API est simulée. Les séries sont « constantes » (même température chaque jour),
pour que les résultats se calculent à la main :
    t_min = 5 °C, t_max = 15 °C, precip = 1 mm, chaque jour ; la fenêtre du 1er avril au 31 octobre compte
    30 + 31 + 30 + 31 + 31 + 30 + 31 = 214 jours.
    Blé tendre (base 0 °C)  : (5 + 15) / 2 - 0  = 10 °C·j par jour -> 2140 °C·j par an, soit 2140 / 2150 = 99,5 %
                              de la maturité : « à risque » (au moins 90 %, moins de 100 %).
    Vigne (base 10 °C)      : (5 + 15) / 2 - 10 =  0 °C·j par jour ->    0 °C·j par an : « non viable ».
    Aucun jour de gel ni de forte chaleur pour les trois cultures du test.
    Le bilan hydrique varie à peine d'une année à l'autre (les années bissextiles décalent d'un jour le calcul de
    l'ET0) : l'écart-type de la référence est de l'ordre de 0,5 mm, et chaque horizon est à moins de 0,2 mm de la
    référence, donc « viable » pour l'eau.
"""
import sys
from datetime import date, timedelta

from data.executeur_tests import lancer
from models.client_api import ClientAPIErreur, HORIZONS
from scripts.diagnostic_cultures import (diagnostiquer, lignes_detail, ligne_matrice, lire_cultures_du_script,
                                         resume, _sans_accent)

COMMUNES = [("51454", "Reims", 49.2583, 4.0317), ("31555", "Toulouse", 43.6, 1.44)]
CULTURES = {c: v for c, v in lire_cultures_du_script().items() if c in ("ble_tendre", "vigne", "olivier")}


def serie_constante(code_insee, horizon):
    debut, fin = (date.fromisoformat(d) for d in HORIZONS[horizon])
    return [{"code_insee": code_insee, "date": (debut + timedelta(days=n)).isoformat(),
             "t_min": 5.0, "t_max": 15.0, "t_moy": 10.0, "precip": 1.0}
            for n in range((fin - debut).days + 1)]


SERIES = {(code, h): serie_constante(code, h) for code, *_ in COMMUNES[:1] for h in HORIZONS}      # calculées une fois


def obtenir(code_insee, modele, horizon):
    return SERIES[(code_insee, horizon)]


def lancer_diagnostic(communes=COMMUNES[:1], obtenir_serie=obtenir, attendre=lambda s: None):
    sortie = []
    resultats = diagnostiquer(communes, CULTURES, "MRI_AGCM3_2_S", obtenir_serie, ClientAPIErreur,
                              attendre=attendre, afficher=sortie.append)
    return resultats, sortie


def test_les_cultures_sont_lues_dans_le_script_sql():
    cultures = lire_cultures_du_script()
    assert sorted(cultures) == ["ble_tendre", "mais_grain", "olivier", "pomme_de_terre", "tournesol", "vigne"], cultures
    vigne = cultures["vigne"]
    assert (vigne["t_base_c"], vigne["plafond_gdd_c"], vigne["gdd_maturite_cj"], vigne["seuil_gel_c"],
            vigne["seuil_stress_thermique_c"], vigne["besoin_eau_mm"]) == (10.0, None, 1300.0, -2.0, 35.0, 400.0)
    assert cultures["olivier"]["gdd_maturite_cj"] is None, "NULL doit devenir None"
    assert cultures["mais_grain"]["plafond_gdd_c"] == 30.0 and cultures["ble_tendre"]["seuil_gel_c"] == -4.0


def test_verdicts_et_facteur_limitant_calcules_a_la_main():
    resultats, _ = lancer_diagnostic()
    reims = resultats[0]["cultures"]
    for c in reims["vigne"]:
        assert (c["verdict"], c["facteur"]) == ("non_viable", ["gdd"]), c       # 0 °C·j : non viable, même en référence
    for c in reims["ble_tendre"]:
        assert (c["verdict"], c["facteur"]) == ("a_risque", ["gdd"]), c         # 2140 / 2150 = 99,5 %
    for c in reims["olivier"]:
        assert (c["verdict"], c["facteur"]) == ("viable", None), c              # pas d'objectif GDD, ni gel ni chaleur


def test_les_indicateurs_du_detail_ont_les_valeurs_attendues():
    resultats, _ = lancer_diagnostic()
    c2030 = resultats[0]["cultures"]["ble_tendre"][1]
    assert c2030["horizon"] == "2030"
    assert c2030["indicateurs"]["gdd"] == {"valeur": 2140.0, "verdict": "a_risque"}
    assert c2030["indicateurs"]["jours_gel"] == {"valeur": 0.0, "verdict": "viable"}
    assert c2030["indicateurs"]["stress_thermique"] == {"valeur": 0.0, "verdict": "viable"}
    eau_ref = resultats[0]["cultures"]["ble_tendre"][0]["indicateurs"]["bilan_hydrique"]
    eau_2030 = c2030["indicateurs"]["bilan_hydrique"]
    assert eau_ref["verdict"] == "viable" == eau_2030["verdict"], (eau_ref, eau_2030)
    assert abs(eau_2030["valeur"] - eau_ref["valeur"]) < 0.2, (eau_ref, eau_2030)      # presque la référence


def test_la_reference_de_l_eau_est_recalculee_depuis_la_serie_de_reference():
    resultats, _ = lancer_diagnostic()
    reference = resultats[0]["reference"]
    assert reference["nb_annees"] == 30, reference                                          # 1991-2020 : 30 années
    assert 0 < reference["ecart_type_mm"] < 1 and -364 < reference["bilan_moyen_mm"] < -363, reference


def test_la_ligne_de_la_matrice_montre_les_lettres_et_le_facteur():
    resultats, _ = lancer_diagnostic()
    reims = resultats[0]
    ligne = ligne_matrice(reims, "vigne", reims["cultures"]["vigne"])
    assert ligne.startswith("Reims ") and "vigne" in ligne, ligne
    assert "reference N(gdd)" in ligne and "2030 N(gdd)" in ligne and "2050 N(gdd)" in ligne, ligne
    assert "2040 R(gdd)" in ligne_matrice(reims, "ble_tendre", reims["cultures"]["ble_tendre"])
    assert "2040 V" in ligne_matrice(reims, "olivier", reims["cultures"]["olivier"]) and "(" not in ligne_matrice(
        reims, "olivier", reims["cultures"]["olivier"]), "pas de facteur quand tout est viable"


def test_le_detail_montre_la_valeur_du_gdd_et_sa_part_de_la_maturite():
    resultats, _ = lancer_diagnostic()
    texte = "\n".join(lignes_detail(resultats[0], CULTURES, CULTURES))
    ligne = [l for l in texte.split("\n") if l.startswith("ble_tendre") and " 2030 " in l][0]
    assert "gdd 2140.0 = 99.5 % de 2150 [R]" in ligne, ligne
    assert "gel 0.0 j [V]" in ligne and "chaleur 0.0 j [V]" in ligne and "=> viabilité R (gdd)" in ligne, ligne
    assert "Référence de l'eau pour Reims : bilan moyen -363 mm" in texte and "(30 années)" in texte, texte


def test_une_commune_en_echec_ne_bloque_pas_les_autres():
    def obtenir_avec_panne(code, modele, horizon):
        if code == "31555":
            raise ClientAPIErreur("Le service climatique ne répond pas.", "HTTP 503")
        return obtenir(code, modele, horizon)

    resultats, sortie = lancer_diagnostic(COMMUNES, obtenir_avec_panne)
    assert "echec" not in resultats[0] and resultats[0]["nom"] == "Reims"
    assert resultats[1]["nom"] == "Toulouse" and "echec" in resultats[1], resultats[1]
    assert any("Toulouse" in ligne and "ECHEC" in ligne for ligne in sortie), sortie
    assert "Communes non vérifiées (l'API n'a pas répondu) : Toulouse" in resume(resultats, CULTURES)


def test_une_limite_429_fait_une_pause_puis_reessaie():
    appels, pauses = [], []

    def obtenir_429_une_fois(code, modele, horizon):
        appels.append(horizon)
        if len(appels) == 1:
            raise ClientAPIErreur("Trop de demandes.", "HTTP 429 (Retry-After 60 s)")
        return obtenir(code, modele, horizon)

    resultats, sortie = lancer_diagnostic(obtenir_serie=obtenir_429_une_fois, attendre=pauses.append)
    assert "echec" not in resultats[0] and pauses == [70], pauses
    assert appels[:2] == ["reference", "reference"], "la même série est redemandée après la pause"
    assert any("pause de 70 s" in ligne for ligne in sortie)


def test_le_resume_compte_les_combinaisons_non_viables_et_l_indicateur_qui_bloque():
    resultats, _ = lancer_diagnostic()
    lignes = resume(resultats, CULTURES).split("\n")
    vigne = [l for l in lignes if l.strip().startswith("vigne")][0]
    assert "4 sur 4" in vigne and "bloque : gdd 4 fois" in vigne, vigne
    ble = [l for l in lignes if l.strip().startswith("ble_tendre")][0]
    assert "0 sur 4" in ble and "bloque" not in ble, ble


LIMITE_DU_JOUR = ClientAPIErreur("Trop de demandes.", "HTTP 429 (Retry-After 52899 s)")      # environ 14 h 41


def obtenir_sauf(horizons_non_recus):
    """L'API simulée refuse (limite de la journée) les horizons demandés et répond pour les autres."""
    def obtenir_serie(code, modele, horizon):
        if horizon in horizons_non_recus:
            raise LIMITE_DU_JOUR
        return obtenir(code, modele, horizon)
    return obtenir_serie


def test_un_horizon_non_recu_n_empeche_pas_de_calculer_les_autres():
    pauses = []
    resultats, sortie = lancer_diagnostic(obtenir_serie=obtenir_sauf({"2030"}), attendre=pauses.append)
    reims = resultats[0]
    assert "echec" not in reims and list(reims["manquants"]) == ["2030"] and pauses == [], "aucune pause : limite longue"
    vigne = reims["cultures"]["vigne"]
    assert [c["horizon"] for c in vigne] == ["reference", "2030", "2040", "2050"]
    assert vigne[1]["manquant"] and vigne[1]["verdict"] is None
    assert [vigne[i]["verdict"] for i in (0, 2, 3)] == ["non_viable"] * 3
    assert any("partiel" in ligne and "2030" in ligne for ligne in sortie), sortie
    ligne = ligne_matrice(reims, "vigne", vigne)
    assert "2030 (pas reçu)" in ligne and "2040 N(gdd)" in ligne, ligne
    lignes = resume(resultats, CULTURES).split("\n")
    assert "3 sur 3" in [l for l in lignes if l.strip().startswith("vigne")][0], "seules les cellules reçues comptent"
    texte = "\n".join(lignes)
    assert "Horizons pas reçus (le reste est calculé) : Reims (2030)" in texte and "14 h 41 min" in texte, texte


def test_sans_la_reference_pas_de_verdict_pour_l_eau_mais_les_autres_indicateurs_restent():
    resultats, _ = lancer_diagnostic(obtenir_serie=obtenir_sauf({"reference"}))
    reims = resultats[0]
    assert reims["reference"] is None
    ble_2030 = reims["cultures"]["ble_tendre"][1]
    assert ble_2030["indicateurs"]["bilan_hydrique"]["verdict"] is None, "sans référence, pas de verdict pour l'eau"
    assert ble_2030["indicateurs"]["gdd"]["valeur"] == 2140.0 and ble_2030["verdict"] == "a_risque"
    texte = "\n".join(lignes_detail(reims, CULTURES, CULTURES))
    assert "pas reçue, donc pas de verdict pour l'eau" in texte and "pas reçu de l'API" in texte, texte


def test_aucune_serie_recue_donne_un_echec_sans_pause_et_le_conseil():
    pauses = []
    resultats, sortie = lancer_diagnostic(obtenir_serie=obtenir_sauf({"reference", "2030", "2040", "2050"}),
                                          attendre=pauses.append)
    assert "echec" in resultats[0] and pauses == []
    assert "autre réseau" in resume(resultats, CULTURES)


def test_les_periodes_propres_a_une_culture_visent_des_cultures_qui_existent_dans_le_script():
    from data.calcul_indicateurs import FENETRES_PAR_CULTURE
    cultures = lire_cultures_du_script()
    for culture, _indicateur in FENETRES_PAR_CULTURE:
        assert culture in cultures, f"{culture} a une période propre mais n'existe pas dans Dim_Culture"
    assert cultures["ble_tendre"]["seuil_stress_thermique_c"] == 30.0
    assert cultures["pomme_de_terre"]["seuil_stress_thermique_c"] == 30.0


def test_canicule_d_aout_et_gel_d_hiver_de_bout_en_bout():
    # Mêmes séries que ci-dessus, mais août à 38 °C (t_max) et de novembre à mars à -12 °C (t_min).
    # Blé (stress > 30 °C, mai-juillet) : août ne compte pas -> 0 jour de chaleur. Vigne (stress > 35 °C,
    # avril-octobre) : les 31 jours d'août comptent -> 31 jours, non viable (chaleur). Olivier (gel < -8 °C,
    # novembre-mars) : 30 + 31 + 31 + 28 + 31 = 151 jours par an (152 les années bissextiles) -> non viable (gel).
    def chaud_et_froid(code, modele, horizon):
        serie = []
        for ligne in SERIES[(code, horizon)]:
            mois = int(ligne["date"][5:7])
            serie.append({**ligne, "t_max": 38.0 if mois == 8 else ligne["t_max"],
                          "t_min": -12.0 if (mois >= 11 or mois <= 3) else ligne["t_min"]})
        return serie
    resultats, _ = lancer_diagnostic(obtenir_serie=chaud_et_froid)
    cultures = resultats[0]["cultures"]
    ble_2050 = cultures["ble_tendre"][3]
    assert ble_2050["horizon"] == "2050"
    assert ble_2050["indicateurs"]["stress_thermique"] == {"valeur": 0.0, "verdict": "viable"}, ble_2050
    vigne_2050 = cultures["vigne"][3]
    assert vigne_2050["indicateurs"]["stress_thermique"] == {"valeur": 31.0, "verdict": "non_viable"}, vigne_2050
    olivier_2050 = cultures["olivier"][3]
    gel = olivier_2050["indicateurs"]["jours_gel"]
    assert 151.0 <= gel["valeur"] <= 152.0 and gel["verdict"] == "non_viable", olivier_2050
    assert olivier_2050["verdict"] == "non_viable" and olivier_2050["facteur"] == ["jours_gel"], olivier_2050


def test_le_nom_de_la_commune_se_compare_sans_accent_ni_majuscule():
    assert _sans_accent("Orléans") == _sans_accent("ORLEANS") == "orleans"


if __name__ == "__main__":
    sys.exit(lancer(globals()))
