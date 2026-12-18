"""
Tests du module calcul_indicateurs.py — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

Lancer :   python test_calcul_indicateurs.py
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = au moins un échec).

Règles de ce fichier :
  * chaque résultat attendu est CALCULÉ À LA MAIN (le calcul est écrit en commentaire) puis écrit en dur ;
    on ne recopie jamais la sortie de la fonction dans le test ;
  * les tests vérifient la VALEUR calculée, pas seulement l'absence d'erreur ;
  * les seuils des cultures sont ceux du référentiel sourcé, copiés dans DimsTest ci-dessous
    (jeu de test fixe, indépendant de la base). Les tests avec la vraie base sont dans test_seuils_base.py.
"""
import sys
from datetime import date, timedelta

import calcul_indicateurs as calc
from calcul_indicateurs import calculer_indicateur
from executeur_tests import lancer


# ======================================================================================
# Jeu de données de test (fixe, hors base) : mêmes valeurs que Dim_Culture / Dim_Commune
# ======================================================================================
class DimsTest:
    CULTURES = {
        "vigne":      {"t_base_c": 10, "plafond_gdd_c": None, "gdd_maturite_cj": 1300,
                       "seuil_gel_c": -2, "seuil_stress_thermique_c": 35, "besoin_eau_mm": 400},
        "mais_grain": {"t_base_c": 6, "plafond_gdd_c": 30, "gdd_maturite_cj": 1600,
                       "seuil_gel_c": 0, "seuil_stress_thermique_c": 35, "besoin_eau_mm": 495},
        "ble_tendre": {"t_base_c": 0, "plafond_gdd_c": None, "gdd_maturite_cj": 2150,
                       "seuil_gel_c": -4, "seuil_stress_thermique_c": 30, "besoin_eau_mm": 500},
        "pomme_de_terre": {"t_base_c": 6, "plafond_gdd_c": None, "gdd_maturite_cj": 1500,
                           "seuil_gel_c": -2, "seuil_stress_thermique_c": 30, "besoin_eau_mm": 600},
        "olivier":    {"t_base_c": 10, "plafond_gdd_c": None, "gdd_maturite_cj": None,
                       "seuil_gel_c": -8, "seuil_stress_thermique_c": 40, "besoin_eau_mm": 300},
    }
    COMMUNES = {"51454": {"latitude": 49.2583}}          # Reims
    MODELES = {"MRI_AGCM3_2_S", "CMCC_CM2_VHR4"}
    # Bilan hydrique de référence 1991-2020 (table Ref_Bilan_Hydrique) : Reims, modèle MRI_AGCM3_2_S,
    # bilan moyen -300 mm, écart-type 40 mm. Seuils du verdict : 0,75 x 40 = 30 mm ; 1,5 x 40 = 60 mm.
    REFERENCES_BILAN = {("51454", "MRI_AGCM3_2_S"): {"bilan_moyen_mm": -300.0, "ecart_type_mm": 40.0}}

    def lire_culture(self, code):
        return self.CULTURES.get(code)

    def lire_commune(self, code):
        return self.COMMUNES.get(code)

    def modele_existe(self, nom):
        return nom in self.MODELES

    def lire_reference_bilan(self, code_insee, nom_modele):
        return self.REFERENCES_BILAN.get((code_insee, nom_modele))


def dims_avec_reference(bilan_moyen_mm, ecart_type_mm):
    """Dimensions de test dont la référence du bilan hydrique de Reims est choisie par le test."""
    dims = DimsTest()
    dims.REFERENCES_BILAN = {("51454", "MRI_AGCM3_2_S"):
                             {"bilan_moyen_mm": bilan_moyen_mm, "ecart_type_mm": ecart_type_mm}}
    return dims


DIMS = DimsTest()
MODELE = "MRI_AGCM3_2_S"
IDENTITE = {"id_session": "session-de-test", "id_utilisateur": None}


def jour(date, t_min=10.0, t_max=20.0, precip=0.0, code_insee="51454"):
    """Une ligne de la série, au format du contrat (partie A)."""
    t_moy = None if (t_min is None or t_max is None) else (t_min + t_max) / 2
    return {"code_insee": code_insee, "date": date, "t_min": t_min, "t_max": t_max,
            "t_moy": t_moy, "precip": precip}


def appeler(serie, culture, indicateur, horizon="2050", identite=IDENTITE, modele=MODELE, dims=None):
    return calculer_indicateur(serie, culture, indicateur, horizon, modele, identite, dims or DIMS)


def verifier(resultat, **attendu):
    """Vérifie les champs attendus d'un résultat (les nombres sont comparés à 1e-9 près)."""
    assert "erreur" not in resultat, f"erreur inattendue : {resultat}"
    for cle, valeur_attendue in attendu.items():
        obtenu = resultat[cle]
        if isinstance(valeur_attendue, float):
            assert obtenu is not None and abs(obtenu - valeur_attendue) < 1e-9, \
                f"{cle} : attendu {valeur_attendue}, obtenu {obtenu}"
        else:
            assert obtenu == valeur_attendue, f"{cle} : attendu {valeur_attendue!r}, obtenu {obtenu!r}"


def verifier_erreur(resultat, code):
    assert resultat.get("erreur") == code, f"attendu l'erreur {code}, obtenu {resultat}"


# ======================================================================================
# Cas du contrat (partie F), valeurs calculées à la main
# ======================================================================================
def test_gel_journee_exactement_au_seuil():
    # vigne : seuil_gel_c = -2.0, règle STRICTE t_min < -2.0
    # -5.0 oui ; -1.0 non ; -3.2 oui ; 0.4 non ; -2.0 non (pile au seuil)  ->  2 jours de gel, 1 année
    serie = [jour("2050-04-10", t_min=-5.0), jour("2050-04-11", t_min=-1.0), jour("2050-04-12", t_min=-3.2),
             jour("2050-04-13", t_min=0.4), jour("2050-04-14", t_min=-2.0)]
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=2.0, nb_annees=1, nb_jours_ignores=0, verdict="a_risque")      # 0 < 2 <= 3


def test_gel_annee_sans_aucun_gel():
    # vigne : t_min = 2.5, 4.0, 8.2, tous >= -2.0  ->  0 jour de gel  ->  viable
    serie = [jour("2050-04-10", t_min=2.5), jour("2050-04-11", t_min=4.0), jour("2050-05-01", t_min=8.2)]
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=0.0, nb_annees=1, nb_jours_ignores=0, verdict="viable")


def test_gel_valeur_manquante_ignoree():
    # vigne : -5.0, null, -3.2, 0.4  ->  gel : 2 jours ; 1 jour ignoré sur 4 (25 %, donc accepté)
    serie = [jour("2050-04-10", t_min=-5.0), jour("2050-04-11", t_min=None),
             jour("2050-04-12", t_min=-3.2), jour("2050-04-13", t_min=0.4)]
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=2.0, nb_annees=1, nb_jours_ignores=1, verdict="a_risque")


def test_exactement_la_moitie_manquante_est_acceptee():
    # 2 jours dont 1 null : 1/2 = 50 %. Le contrat dit « PLUS de 50 % » -> 50 % pile reste accepté.
    # gel : -5.0 compte (1 jour), le null est ignoré  ->  valeur 1.0
    serie = [jour("2050-04-10", t_min=-5.0), jour("2050-04-11", t_min=None)]
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=1.0, nb_annees=1, nb_jours_ignores=1, verdict="a_risque")


def test_plus_de_la_moitie_manquante_donne_une_erreur():
    # 3 jours dont 2 null : 2/3 = 67 % > 50 %
    serie = [jour("2050-04-10", t_min=-5.0), jour("2050-04-11", t_min=None), jour("2050-04-12", t_min=None)]
    verifier_erreur(appeler(serie, "vigne", "jours_gel"), "DONNEES_INSUFFISANTES")


def test_stress_thermique_journee_exactement_au_seuil():
    # mais_grain : seuil 35.0, règle STRICTE t_max > 35.0
    # 38.0 oui ; 35.0 non (pile au seuil) ; 36.1 oui  ->  2 jours ; 2 <= 5  ->  viable
    serie = [jour("2050-07-01", t_max=38.0), jour("2050-07-02", t_max=35.0), jour("2050-07-03", t_max=36.1)]
    verifier(appeler(serie, "mais_grain", "stress_thermique"),
             valeur=2.0, nb_annees=1, nb_jours_ignores=0, verdict="viable", unite="jours")


def test_stress_thermique_canicule_prolongee():
    # mais_grain : 6 jours de suite à 38.0 °C > 35  ->  6 jours ; 5 < 6 <= 15  ->  a_risque
    serie = [jour(f"2050-07-{j:02d}", t_max=38.0) for j in range(10, 16)]
    verifier(appeler(serie, "mais_grain", "stress_thermique"),
             valeur=6.0, nb_annees=1, nb_jours_ignores=0, verdict="a_risque")


def test_gdd_avec_plafond_mais():
    # mais_grain : t_base 6, plafond 30.   gdd = max( (t_min + min(t_max, 30)) / 2 - 6 , 0 )
    # J1 : t_min 14, t_max 38 -> plafonné à 30 : (14 + 30) / 2 - 6 = 16
    # J2 : t_min 2,  t_max 8  : (2 + 8) / 2 - 6 = -1 -> ramené à 0
    # total 16 sur 1 année ; 16 / 1600 = 0.01 < 0.9  ->  non_viable
    serie = [jour("2050-07-01", t_min=14.0, t_max=38.0), jour("2050-07-02", t_min=2.0, t_max=8.0)]
    verifier(appeler(serie, "mais_grain", "gdd"),
             valeur=16.0, nb_annees=1, nb_jours_ignores=0, verdict="non_viable", unite="°C·j")


def test_gdd_sans_plafond_vigne_utilise_t_max():
    # vigne : t_base 10, pas de plafond (null) -> on prend t_max tel quel
    # (10 + 40) / 2 - 10 = 15  (un plafond de 30 donnerait (10+30)/2 - 10 = 10 : ce serait faux)
    serie = [jour("2050-07-01", t_min=10.0, t_max=40.0)]
    verifier(appeler(serie, "vigne", "gdd"), valeur=15.0, nb_annees=1, nb_jours_ignores=0)


def test_gdd_olivier_sans_maturite_donne_un_verdict_null():
    # olivier : t_base 10, gdd_maturite_cj = null  ->  pas de verdict possible
    # (10 + 25) / 2 - 10 = 7.5
    serie = [jour("2050-06-01", t_min=10.0, t_max=25.0)]
    verifier(appeler(serie, "olivier", "gdd"), valeur=7.5, verdict=None)

def test_gdd_moyenne_sur_plusieurs_annees():
    # mais_grain : t_base 6, plafond 30
    # 2049 : (10 + 20)/2 - 6 = 9.0
    # 2050 : (14 + 26)/2 - 6 = 14.0
    # moyenne sur 2 ans = (9.0 + 14.0) / 2 = 11.5
    serie = [jour("2049-05-10", t_min=10.0, t_max=20.0), jour("2050-05-10", t_min=14.0, t_max=26.0)]
    verifier(appeler(serie, "mais_grain", "gdd"), valeur=11.5, nb_annees=2, nb_jours_ignores=0)
    
def test_bilan_hydrique_un_jour_sans_pluie():
    # vigne, Reims (49.2583 °N), 21 juin 2050 (jour 172), t_min 12, t_max 25, précip 0
    # Tmoy = 18.5 ; sqrt(25 - 12) = 3.6056 ; Ra = 41.8 MJ/m²/j x 0.408 = 17.06 mm/j
    # ET0 = 0.0023 x (18.5 + 17.8) x 3.6056 x 17.06 = 5.13 mm   ->   bilan = 0 - 5.13 = -5.13
    # Verdict : référence de Reims = -300 mm (écart-type 40 mm). -5.13 est bien MEILLEUR que la référence :
    # aucune aggravation (-300 - (-5.13) = -294.87 mm, négatif)  ->  viable
    r = appeler([jour("2050-06-21", t_min=12.0, t_max=25.0, precip=0.0)], "vigne", "bilan_hydrique")
    verifier(r, nb_annees=1, nb_jours_ignores=0, verdict="viable", unite="mm")
    assert abs(r["valeur"] - (-5.13)) <= 0.05, f"bilan attendu -5.13 (+/- 0.05), obtenu {r['valeur']}"


def test_bilan_hydrique_avec_pluie():
    # même jour, mais 20 mm de pluie : 20 - 5.13 = +14.87 mm, encore moins sec que la référence  ->  viable
    r = appeler([jour("2050-06-21", t_min=12.0, t_max=25.0, precip=20.0)], "vigne", "bilan_hydrique")
    verifier(r, verdict="viable")
    assert abs(r["valeur"] - 14.87) <= 0.05, f"bilan attendu 14.87 (+/- 0.05), obtenu {r['valeur']}"


def test_bilan_hydrique_nul_sans_pluie_et_sans_evapotranspiration():
    # t_min = t_max = 15 °C : aucun écart de température, donc ET0 = 0 (formule de Hargreaves) ; précip 0
    # bilan = 0 - 0 = 0 mm exactement ; plus humide que la référence de Reims (-300 mm)  ->  viable
    r = appeler([jour("2050-06-21", t_min=15.0, t_max=15.0, precip=0.0)], "vigne", "bilan_hydrique")
    verifier(r, nb_annees=1, nb_jours_ignores=0, verdict="viable", unite="mm", valeur=0.0)


def test_rayonnement_extraterrestre_valeur_publiee_fao56():
    # Valeur de référence publiée (FAO-56, exemple 8) : latitude 20 °S, 3 septembre (jour 246)
    # Ra = 32.2 MJ/m²/jour. Le module renvoie des mm/jour : on divise par 0.408 pour comparer.
    ra_mj = calc.rayonnement_extraterrestre_mm_jour(-20.0, 246) / 0.408
    assert abs(ra_mj - 32.2) <= 0.1, f"Ra attendu 32.2 MJ/m²/j, obtenu {ra_mj:.2f}"


def test_viabilite_prend_le_pire_verdict():
    # vigne ; 10/04 : t_min -5, t_max 12, précip 2 ; 10/07 : t_min 15, t_max 37, précip 0
    #   jours_gel        : 1 jour (-5 < -2)                        -> 1.0 -> a_risque
    #   gdd              : J1 (-5+12)/2-10 = -6.5 -> 0 ; J2 (15+37)/2-10 = 16   -> 16 / 1300 < 0.9 -> non_viable
    #   stress_thermique : J2 37 > 35 -> 1 jour                    -> viable
    #   bilan_hydrique   : petit déficit (environ -8 mm), très au-dessus de la référence de Reims (-300 mm) -> viable
    # pire verdict = non_viable ; valeur et unité null ; jours ignorés : max des quatre = 0
    serie = [jour("2050-04-10", t_min=-5.0, t_max=12.0, precip=2.0),
             jour("2050-07-10", t_min=15.0, t_max=37.0, precip=0.0)]
    verifier(appeler(serie, "vigne", "viabilite"),
             indicateur="viabilite", verdict="non_viable", valeur=None, unite=None, nb_jours_ignores=0,
             facteur_limitant=["gdd"])
    verifier(appeler(serie, "vigne", "jours_gel"), valeur=1.0, verdict="a_risque")
    verifier(appeler(serie, "vigne", "gdd"), valeur=16.0, verdict="non_viable")
    verifier(appeler(serie, "vigne", "stress_thermique"), valeur=1.0, verdict="viable")
    assert appeler(serie, "vigne", "bilan_hydrique")["verdict"] == "viable"


def test_facteur_limitant_plusieurs_responsables_dans_l_ordre_des_indicateurs():
    # vigne, 2050. 4 jours d'avril à -3.0 (gel) puis 90 jours (1er juin -> 29 août) à t_min 20 / t_max 30, sans pluie.
    #   jours_gel        : 4 jours de gel -> 4.0 > 3                      -> non_viable
    #   gdd              : 90 x ((20+30)/2 - 10) = 90 x 15 = 1350 >= 1300  -> viable (les jours d'avril donnent 0)
    #   stress_thermique : t_max 30 jamais > 35                            -> viable
    #   bilan_hydrique   : environ -449 mm contre une référence de -300 mm (σ 40) : aggravation > 1,5 σ -> non_viable
    # Les deux responsables sont jours_gel puis bilan_hydrique, DANS CET ORDRE ; viable et sans responsable : gdd, stress.
    serie = [jour(f"2050-04-{j:02d}", t_min=-3.0, t_max=5.0) for j in (10, 11, 12, 13)]
    jour_1 = date(2050, 6, 1)
    serie += [jour((jour_1 + timedelta(days=n)).isoformat(), t_min=20.0, t_max=30.0, precip=0.0) for n in range(90)]
    dims = dims_avec_reference(-300.0, 40.0)
    assert appeler(serie, "vigne", "jours_gel", dims=dims)["verdict"] == "non_viable"
    verifier(appeler(serie, "vigne", "gdd", dims=dims), valeur=1350.0, verdict="viable")
    assert appeler(serie, "vigne", "stress_thermique", dims=dims)["verdict"] == "viable"
    assert appeler(serie, "vigne", "bilan_hydrique", dims=dims)["verdict"] == "non_viable"
    verifier(appeler(serie, "vigne", "viabilite", dims=dims), verdict="non_viable",
             facteur_limitant=["jours_gel", "bilan_hydrique"])


def test_facteur_limitant_null_quand_tout_est_viable():
    # olivier (pas de maturité : le verdict gdd est null et la viabilité l'ignore). Un jour doux, un peu de pluie.
    # Le gel de l'olivier se compte en hiver (décision 16) : on ajoute un jour d'hiver sans gel (0.0 > -8.0).
    serie = [jour("2050-06-20", t_min=12.0, t_max=25.0, precip=3.0), jour("2050-01-15", t_min=0.0, t_max=8.0)]
    r = appeler(serie, "olivier", "viabilite")
    verifier(r, verdict="viable", facteur_limitant=None)
    assert appeler(serie, "olivier", "gdd")["verdict"] is None


def test_facteur_limitant_est_toujours_null_pour_les_quatre_indicateurs():
    serie = [jour("2050-04-10", t_min=-5.0, t_max=12.0), jour("2050-07-10", t_min=15.0, t_max=37.0)]
    for indicateur in ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique"):
        assert appeler(serie, "vigne", indicateur)["facteur_limitant"] is None, indicateur


def test_moyenne_sur_plusieurs_annees():
    # vigne : 2049 -> 2 jours à -4.0 (total 2) ; 2050 -> 4 jours à -3.5 (total 4)
    # valeur = (2 + 4) / 2 = 3.0 ; 2 années ; 0 < 3.0 <= 3  ->  a_risque
    serie = ([jour(f"2049-04-{j:02d}", t_min=-4.0) for j in (10, 11)]
             + [jour(f"2050-04-{j:02d}", t_min=-3.5) for j in (10, 11, 12, 13)])
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=3.0, nb_annees=2, nb_jours_ignores=0, verdict="a_risque")


def test_une_annee_sans_aucun_jour_valide_n_est_pas_comptee():
    # Contrat : nb_annees = années qui ont AU MOINS UN JOUR VALIDE dans la fenêtre.
    # 2049 : 1 seul jour, t_min = null (aucun jour valide) -> l'année 2049 n'est pas comptée
    # 2050 : 3 jours à -4.0 -> total 3
    # ignorés : 1 sur 4 (25 %). valeur = 3 / 1 année = 3.0  (et non 3 / 2 = 1.5)
    serie = [jour("2049-04-10", t_min=None)] + [jour(f"2050-04-{j:02d}", t_min=-4.0) for j in (10, 11, 12)]
    verifier(appeler(serie, "vigne", "jours_gel"),
             valeur=3.0, nb_annees=1, nb_jours_ignores=1, verdict="a_risque")


def test_valeur_aberrante_t_max_inferieur_a_t_min_ignoree_pour_le_gdd():
    # Contrat : pour le gdd, un jour est ignoré si t_max < t_min (donnée impossible).
    # vigne : J1 (10, 20) -> (10+20)/2 - 10 = 5 ; J2 (20, 10) aberrant -> ignoré
    # ignorés : 1 sur 2 (50 %, accepté). valeur = 5.0 ; 5 / 1300 < 0.9 -> non_viable
    serie = [jour("2050-07-01", t_min=10.0, t_max=20.0), jour("2050-07-02", t_min=20.0, t_max=10.0)]
    verifier(appeler(serie, "vigne", "gdd"),
             valeur=5.0, nb_annees=1, nb_jours_ignores=1, verdict="non_viable")


def test_valeur_aberrante_t_max_inferieur_a_t_min_ignoree_pour_le_bilan_hydrique():
    # même règle pour le bilan : le jour aberrant (t_min 20, t_max 10) est ignoré, il n'est PAS calculé
    # (sinon sqrt(10 - 20) planterait). 2 jours dont 1 aberrant = 50 % : accepté.
    serie = [jour("2050-07-01", t_min=12.0, t_max=25.0, precip=0.0),
             jour("2050-07-02", t_min=20.0, t_max=10.0, precip=0.0)]
    r = appeler(serie, "vigne", "bilan_hydrique")
    verifier(r, nb_annees=1, nb_jours_ignores=1)
    assert r["valeur"] < 0, f"le bilan d'un jour sans pluie doit être négatif, obtenu {r['valeur']}"


def test_fenetre_1er_avril_31_octobre_bornes_comprises():
    # Seuls les jours du 1er avril au 31 octobre comptent ; les autres sont filtrés SANS être des « ignorés ».
    # 31/03 (hors) ; 01/04 (dedans) ; 31/10 (dedans) ; 01/11 (hors) ; tous à -5.0  ->  2 jours de gel
    serie = [jour(d, t_min=-5.0) for d in ("2050-03-31", "2050-04-01", "2050-10-31", "2050-11-01")]
    verifier(appeler(serie, "vigne", "jours_gel"), valeur=2.0, nb_annees=1, nb_jours_ignores=0)


# --------------------------------------------------------------------------------------
# Périodes propres à une culture (décision 16 du contrat)
# --------------------------------------------------------------------------------------
def test_ble_la_chaleur_compte_de_mai_a_juillet_bornes_comprises():
    # Blé tendre, stress_thermique : seuls les jours du 1er mai au 31 juillet comptent. Tous à 33.0 °C > 30.
    # 30/04 (hors) ; 01/05 (dedans) ; 31/07 (dedans) ; 01/08 (hors)  ->  2 jours ; 2 <= 5  ->  viable
    serie = [jour(d, t_max=33.0) for d in ("2050-04-30", "2050-05-01", "2050-07-31", "2050-08-01")]
    verifier(appeler(serie, "ble_tendre", "stress_thermique"),
             valeur=2.0, nb_annees=1, nb_jours_ignores=0, verdict="viable")


def test_ble_seuil_de_chaleur_30_degres_regle_stricte():
    # Seuil du blé : 30.0, règle STRICTE t_max > 30.0. 30.0 non (pile au seuil) ; 30.1 oui ;
    # 27.0 non (l'ancien seuil de 25.0 l'aurait compté)  ->  1 jour
    serie = [jour("2050-06-10", t_max=30.0), jour("2050-06-11", t_max=30.1), jour("2050-06-12", t_max=27.0)]
    verifier(appeler(serie, "ble_tendre", "stress_thermique"), valeur=1.0, verdict="viable")


def test_pomme_de_terre_seuil_de_chaleur_30_degres_sur_avril_octobre():
    # Pomme de terre : seuil 30.0 (décision 16), règle STRICTE t_max > 30.0, période par défaut avril-octobre.
    # 30.0 non (pile au seuil) ; 30.1 oui ; 29.0 non (l'ancien seuil de 28.0 l'aurait compté) ;
    # 32.0 le 15 août oui (août compte pour la pomme de terre)  ->  2 jours ; 2 <= 5  ->  viable
    serie = [jour("2050-06-10", t_max=30.0), jour("2050-06-11", t_max=30.1), jour("2050-06-12", t_max=29.0),
             jour("2050-08-15", t_max=32.0)]
    verifier(appeler(serie, "pomme_de_terre", "stress_thermique"), valeur=2.0, nb_annees=1, verdict="viable")


def test_ble_chaleur_de_juin_et_juillet_donne_les_verdicts_du_contrat():
    # 6 jours à 33.0 °C en juin  ->  6 jours ; 5 < 6 <= 15  ->  a_risque
    serie = [jour(f"2050-06-{j:02d}", t_max=33.0) for j in range(1, 7)]
    verifier(appeler(serie, "ble_tendre", "stress_thermique"), valeur=6.0, verdict="a_risque")
    # 16 jours à 33.0 °C en juillet  ->  16 jours ; 16 > 15  ->  non_viable
    serie = [jour(f"2050-07-{j:02d}", t_max=33.0) for j in range(1, 17)]
    verifier(appeler(serie, "ble_tendre", "stress_thermique"), valeur=16.0, verdict="non_viable")


def test_ble_chaleur_d_aout_ne_compte_plus():
    # La canicule d'août (après la récolte du blé) n'est plus comptée : aucun jour dans mai-juillet -> SERIE_VIDE
    serie = [jour(f"2050-08-{j:02d}", t_max=38.0) for j in range(1, 20)]
    verifier_erreur(appeler(serie, "ble_tendre", "stress_thermique"), "SERIE_VIDE")


def test_la_periode_propre_au_ble_ne_touche_pas_les_autres_cultures_ni_les_autres_indicateurs():
    # Le même jour d'août à 38.0 °C : compté pour le maïs (seuil 35, période avril-octobre) mais pas pour le blé
    verifier(appeler([jour("2050-08-10", t_max=38.0)], "mais_grain", "stress_thermique"), valeur=1.0)
    # Blé, gel : toujours avril-octobre. 31/03 (hors) ; 01/04 (dedans) ; 31/10 (dedans) ; 01/11 (hors) ; tous à -5.0 < -4
    serie = [jour(d, t_min=-5.0) for d in ("2050-03-31", "2050-04-01", "2050-10-31", "2050-11-01")]
    verifier(appeler(serie, "ble_tendre", "jours_gel"), valeur=2.0, nb_annees=1, nb_jours_ignores=0)


def test_olivier_le_gel_compte_en_hiver_novembre_a_mars_bornes_comprises():
    # Olivier, jours_gel (seuil -8.0, règle stricte) : la période est novembre -> mars, elle enjambe le 1er janvier.
    # 15/01 (dedans) ; 31/03 (dedans) ; 01/04 (hors) ; 31/10 (hors) ; 01/11 (dedans) ; 31/12 (dedans) : tous à -9.0
    # 10/12 à -8.0 (pile au seuil : ne compte pas)  ->  4 jours, 1 année ; 3 < 4  ->  non_viable
    serie = [jour(d, t_min=-9.0) for d in ("2050-01-15", "2050-03-31", "2050-04-01", "2050-10-31", "2050-11-01",
                                           "2050-12-31")]
    serie.append(jour("2050-12-10", t_min=-8.0))
    verifier(appeler(serie, "olivier", "jours_gel"),
             valeur=4.0, nb_annees=1, nb_jours_ignores=0, verdict="non_viable")


def test_olivier_gel_d_un_hiver_a_cheval_sur_deux_annees_et_limites_de_l_horizon():
    # Horizon 2050 = 2041-2050. À -9.0 : 20/12/2040 (hors horizon) ; 10/01/2041 (dedans) ; 20/12/2050 (dedans) ;
    # 10/01/2051 (hors horizon)  ->  2 jours sur 2 années (2041 et 2050) = 1.0 par an ; 1 <= 1 <= 3  ->  a_risque
    serie = [jour(d, t_min=-9.0) for d in ("2040-12-20", "2041-01-10", "2050-12-20", "2051-01-10")]
    verifier(appeler(serie, "olivier", "jours_gel"), valeur=1.0, nb_annees=2, verdict="a_risque")


def test_olivier_le_gel_d_ete_ne_compte_pas_et_une_serie_d_ete_seule_est_vide():
    verifier_erreur(appeler([jour("2050-06-20", t_min=-12.0)], "olivier", "jours_gel"), "SERIE_VIDE")


def test_olivier_viabilite_combine_le_gel_d_hiver_et_les_autres_indicateurs_d_ete():
    # Un jour d'hiver : 15/01 à -9.0 < -8  ->  gel = 1 jour par an  ->  a_risque (1 <= 1 <= 3).
    # Un jour d'été : 15/07, t_max 30.0 < 40  ->  stress 0 jour  ->  viable ; gdd : olivier sans maturité -> null ;
    # bilan hydrique : -5 mm environ, plus humide que la référence (-300 mm)  ->  viable.
    serie = [jour("2050-01-15", t_min=-9.0, t_max=-2.0), jour("2050-07-15", t_min=15.0, t_max=30.0, precip=0.0)]
    r = appeler(serie, "olivier", "viabilite")
    verifier(r, verdict="a_risque", facteur_limitant=["jours_gel"])


def test_fenetre_de_et_dans_fenetre_regles_de_la_periode():
    from calcul_indicateurs import _dans_fenetre, fenetre_de
    assert fenetre_de("vigne", "gdd") == calc.FENETRE == ((4, 1), (10, 31))
    assert fenetre_de("ble_tendre", "stress_thermique") == ((5, 1), (7, 31))
    assert fenetre_de("olivier", "jours_gel") == ((11, 1), (3, 31))
    assert fenetre_de("ble_tendre", "gdd") == calc.FENETRE and fenetre_de("olivier", "stress_thermique") == calc.FENETRE
    # période normale (début avant la fin)
    ete = ((5, 1), (7, 31))
    assert [_dans_fenetre(date(2050, m, j), ete) for m, j in ((4, 30), (5, 1), (7, 31), (8, 1))] == [False, True, True, False]
    # période qui enjambe le 1er janvier
    hiver = ((11, 1), (3, 31))
    assert [_dans_fenetre(date(2050, m, j), hiver) for m, j in
            ((10, 31), (11, 1), (12, 31), (1, 1), (3, 31), (4, 1), (7, 15))] == [False, True, True, True, True, False, False]


def test_les_exceptions_de_periode_sont_bien_formees_et_jamais_pour_le_bilan_hydrique():
    # Le bilan hydrique se compare à une référence calculée sur la période par défaut : jamais d'exception pour lui.
    for (culture, indicateur), (debut, fin) in calc.FENETRES_PAR_CULTURE.items():
        assert indicateur in calc.INDICATEURS and indicateur != "bilan_hydrique", (culture, indicateur)
        assert culture in ("ble_tendre", "olivier"), culture
        for mois, jour_du_mois in (debut, fin):
            date(2051, mois, jour_du_mois)                  # une vraie date, sinon ValueError


def test_horizon_reference_bornes_1991_2020():
    # reference = 1991-2020. 1990 (hors), 1991 (dedans), 2020 (dedans), 2021 (hors), tous à -5.0
    # -> 2 jours de gel sur 2 années (1991, 2020) = 1.0 par an
    serie = [jour(d, t_min=-5.0) for d in ("1990-04-10", "1991-04-10", "2020-04-10", "2021-04-10")]
    verifier(appeler(serie, "vigne", "jours_gel", horizon="reference"),
             valeur=1.0, nb_annees=2, periode="1991-2020", horizon="reference")


def test_horizon_2030_prend_2021_2030():
    # 2030 = 2021-2030. 2020 (hors), 2021 (dedans), 2030 (dedans), 2031 (hors)  ->  2 jours / 2 années = 1.0
    serie = [jour(d, t_min=-5.0) for d in ("2020-04-10", "2021-04-10", "2030-04-10", "2031-04-10")]
    verifier(appeler(serie, "vigne", "jours_gel", horizon="2030"),
             valeur=1.0, nb_annees=2, periode="2021-2030")


# ======================================================================================
# Verdicts : les frontières exactes de la partie C du contrat
# ======================================================================================
def test_verdict_jours_gel_frontieres():
    # Contrat, partie C et décision 15 : viable sous 1 jour de gel par an, à risque de 1 à 3 inclus, non viable au-delà.
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("jours_gel", x, v) for x in (0, 0.1, 0.9, 1, 3, 3.01)] == \
        ["viable", "viable", "viable", "a_risque", "a_risque", "non_viable"]


def test_un_seul_jour_de_gel_en_dix_ans_est_viable():
    # Cas relevé par le prof (maïs à Toulouse : 0,1 jour de gel par an classé « à risque »).
    # vigne, horizon 2050 = 2041-2050 : un jour valide par année, à t_min 5.0 sauf le 10/04/2045 à -3.0 (< -2.0).
    #   total sur les 10 années = 1 jour de gel  ->  1 / 10 = 0.1 jour par an  ->  viable (l'ancienne règle : à risque)
    serie = [jour(f"{an}-04-10", t_min=-3.0 if an == 2045 else 5.0) for an in range(2041, 2051)]
    verifier(appeler(serie, "vigne", "jours_gel"), valeur=0.1, nb_annees=10, verdict="viable")


def test_verdict_stress_thermique_frontieres():
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("stress_thermique", x, v) for x in (5, 5.5, 15, 15.5)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


def test_verdict_gdd_frontieres():
    # vigne, maturité 1300 : viable >= 1300 ; a_risque entre 0.9 x 1300 = 1170 (compris) et 1300 ; sinon non_viable
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("gdd", x, v) for x in (1300, 1299.99, 1170, 1169.99)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


REF_BILAN = {"bilan_moyen_mm": -300.0, "ecart_type_mm": 40.0}


def test_verdict_bilan_hydrique_frontieres():
    # référence -300 mm, écart-type 40 mm ; aggravation = -300 - valeur
    # viable : aggravation < 0,75 x 40 = 30 mm ; a_risque : de 30 mm (compris) à 1,5 x 40 = 60 mm (compris) ;
    # non_viable : au-delà de 60 mm
    #   valeur -300.00 -> 0 mm      -> viable
    #   valeur -329.99 -> 29.99 mm  -> viable
    #   valeur -330.00 -> 30 mm     -> a_risque (pile 0,75 σ)
    #   valeur -360.00 -> 60 mm     -> a_risque (pile 1,5 σ)
    #   valeur -360.01 -> 60.01 mm  -> non_viable
    v = DIMS.lire_culture("vigne")
    valeurs = (-300.0, -329.99, -330.0, -360.0, -360.01)
    assert [calc._verdict("bilan_hydrique", x, v, "2050", REF_BILAN) for x in valeurs] == \
        ["viable", "viable", "a_risque", "a_risque", "non_viable"]


def test_verdict_bilan_hydrique_une_amelioration_est_viable():
    # plus humide que la référence : l'aggravation est négative  ->  viable
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("bilan_hydrique", x, v, "2050", REF_BILAN) for x in (-250.0, 0.0, 120.0)] == \
        ["viable", "viable", "viable"]


def test_verdict_bilan_hydrique_cas_du_prof_mais_a_toulouse():
    # Cas relevé par le prof : maïs à Toulouse, bilan de -299 mm DÈS la référence.
    # Ancienne règle : déficit 299 / besoin 495 = 60 % > 50 %  ->  non_viable, même sans changement climatique.
    # Nouvelle règle : en 2050 le bilan reste à -299 mm, donc aucune aggravation  ->  viable.
    v = DIMS.lire_culture("mais_grain")
    toulouse = {"bilan_moyen_mm": -299.0, "ecart_type_mm": 60.0}
    assert calc._verdict("bilan_hydrique", -299.0, v, "2050", toulouse) == "viable"
    # et s'il s'aggrave de 100 mm (100 / 60 = 1,67 σ > 1,5 σ), le verdict le voit  ->  non_viable
    assert calc._verdict("bilan_hydrique", -399.0, v, "2050", toulouse) == "non_viable"


def test_verdict_bilan_hydrique_ne_depend_pas_de_la_culture():
    # même valeur, même référence : le besoin en eau de la culture n'entre plus dans le verdict
    verdicts = {code: calc._verdict("bilan_hydrique", -345.0, DIMS.lire_culture(code), "2050", REF_BILAN)
                for code in ("vigne", "mais_grain", "olivier")}
    assert verdicts == {"vigne": "a_risque", "mais_grain": "a_risque", "olivier": "a_risque"}, verdicts   # 45 mm : 30 <= 45 <= 60


def test_verdict_bilan_hydrique_a_la_reference_toujours_viable():
    # l'horizon « reference » se compare à lui-même : viable, quelle que soit la valeur, sans lire de référence
    v = DIMS.lire_culture("vigne")
    assert calc._verdict("bilan_hydrique", -999.0, v, "reference", None) == "viable"


def test_verdict_bilan_hydrique_sans_reference_utilisable_donne_none():
    v = DIMS.lire_culture("vigne")
    sans_ligne = None
    sigma_nul = {"bilan_moyen_mm": -300.0, "ecart_type_mm": 0.0}
    sigma_negatif = {"bilan_moyen_mm": -300.0, "ecart_type_mm": -5.0}
    sans_moyenne = {"bilan_moyen_mm": None, "ecart_type_mm": 40.0}
    sans_sigma = {"bilan_moyen_mm": -300.0, "ecart_type_mm": None}
    for ref in (sans_ligne, sigma_nul, sigma_negatif, sans_moyenne, sans_sigma):
        assert calc._verdict("bilan_hydrique", -500.0, v, "2050", ref) is None, ref


# ======================================================================================
# Bilan hydrique : le verdict lit la référence 1991-2020 (calcul complet)
# ======================================================================================
JOUR_SANS_PLUIE = [jour("2050-06-21", t_min=12.0, t_max=25.0, precip=0.0)]          # bilan -5.13 mm (voir plus haut)


def test_bilan_hydrique_le_verdict_depend_de_la_reference():
    # même série (bilan -5.13 mm), trois références : aggravation = 0 - (-5.13) = 5.13 mm
    #   écart-type 10 mm -> 0,51 σ < 0,75 σ  -> viable
    #   écart-type  5 mm -> 1,03 σ           -> a_risque
    #   écart-type  2 mm -> 2,57 σ > 1,5 σ   -> non_viable
    attendus = {10.0: "viable", 5.0: "a_risque", 2.0: "non_viable"}
    for sigma, verdict in attendus.items():
        r = appeler(JOUR_SANS_PLUIE, "vigne", "bilan_hydrique", dims=dims_avec_reference(0.0, sigma))
        assert r["verdict"] == verdict, f"écart-type {sigma} : attendu {verdict}, obtenu {r['verdict']}"


def test_bilan_hydrique_sans_ligne_de_reference_pas_de_verdict_et_viabilite_l_ignore():
    # olivier : pas de maturité -> gdd sans verdict ; gel (t_min 10 > -8) et stress (t_max 20 < 40) : viables.
    # Sans ligne de référence, le bilan n'a pas de verdict non plus : la viabilité vient des deux seuls verdicts : viable.
    # (+ un jour d'hiver sans gel : le gel de l'olivier se compte de novembre à mars, décision 16)
    serie = [jour("2050-07-01", t_min=10.0, t_max=20.0, precip=0.0)]
    avec_hiver = serie + [jour("2050-01-15", t_min=0.0, t_max=8.0)]
    sans_reference = DimsTest()
    sans_reference.REFERENCES_BILAN = {}
    bilan = appeler(serie, "olivier", "bilan_hydrique", dims=sans_reference)
    assert bilan["verdict"] is None and bilan["valeur"] < 0, bilan
    assert appeler(avec_hiver, "olivier", "viabilite", dims=sans_reference)["verdict"] == "viable"
    # avec une référence très sèche-stable (σ 1 mm), le même bilan est une forte aggravation : il fait baisser la viabilité
    stricte = dims_avec_reference(0.0, 1.0)
    assert appeler(serie, "olivier", "bilan_hydrique", dims=stricte)["verdict"] == "non_viable"
    assert appeler(avec_hiver, "olivier", "viabilite", dims=stricte)["verdict"] == "non_viable"


class DimsSansLectureDeReference(DimsTest):
    def lire_reference_bilan(self, code_insee, nom_modele):
        raise AssertionError("la référence ne doit pas être lue pour l'horizon « reference »")


def test_bilan_hydrique_a_la_reference_ne_lit_pas_la_table_et_est_viable():
    serie = [jour("1995-06-21", t_min=12.0, t_max=25.0, precip=0.0)]
    r = appeler(serie, "vigne", "bilan_hydrique", horizon="reference", dims=DimsSansLectureDeReference())
    verifier(r, verdict="viable", periode="1991-2020")
    assert abs(r["valeur"] - (-5.13)) <= 0.05, r["valeur"]


def jour_pluie(date, precip):
    """Un jour sans écart de température (t_max = t_min) : sqrt(0) = 0, donc ET0 = 0 et bilan du jour = pluie."""
    return jour(date, t_min=15.0, t_max=15.0, precip=precip)


def test_bilans_annuels_un_total_par_annee():
    # 1991 : 10 + 5 = 15 ; 1992 : 20 ; 1993 : 30 + 0 = 30
    serie = [jour_pluie("1991-06-01", 10.0), jour_pluie("1991-06-02", 5.0), jour_pluie("1992-06-01", 20.0),
             jour_pluie("1993-06-01", 30.0), jour_pluie("1993-06-02", 0.0)]
    assert calc.bilans_annuels(serie, 49.2583) == {1991: 15.0, 1992: 20.0, 1993: 30.0}


def test_bilans_annuels_ignore_hors_periode_et_hors_fenetre():
    # 1990 : hors de 1991-2020 ; 31 mars et 1er novembre : hors de la fenêtre avril-octobre ; 2021 : hors période
    serie = [jour_pluie("1990-06-01", 99.0), jour_pluie("1991-03-31", 99.0), jour_pluie("1991-04-01", 7.0),
             jour_pluie("1991-10-31", 3.0), jour_pluie("1991-11-01", 99.0), jour_pluie("2021-06-01", 99.0)]
    assert calc.bilans_annuels(serie, 49.2583) == {1991: 10.0}


def test_bilans_annuels_une_annee_sans_jour_valide_n_est_pas_comptee():
    # 1991 : un seul jour, pluie manquante (null) -> année non comptée ; 1992 : 3 jours valides (4, 5, 6) -> 15
    # ignorés : 1 sur 4 (25 %), accepté
    serie = [jour_pluie("1991-06-01", None), jour_pluie("1992-06-01", 4.0), jour_pluie("1992-06-02", 5.0),
             jour_pluie("1992-06-03", 6.0)]
    assert calc.bilans_annuels(serie, 49.2583) == {1992: 15.0}


def test_bilans_annuels_exactement_la_moitie_ignoree_est_acceptee():
    # 2 jours dont 1 sans pluie renseignée : 50 % pile. Comme pour les indicateurs : « plus de 50 % » seulement est refusé.
    serie = [jour_pluie("1991-06-01", 4.0), jour_pluie("1991-06-02", None)]
    assert calc.bilans_annuels(serie, 49.2583) == {1991: 4.0}


def test_bilans_annuels_plus_de_la_moitie_ignoree_donne_un_dictionnaire_vide():
    # 3 jours dont 2 sans pluie renseignée : 67 % > 50 %
    serie = [jour_pluie("1991-06-01", 4.0), jour_pluie("1991-06-02", None), jour_pluie("1991-06-03", None)]
    assert calc.bilans_annuels(serie, 49.2583) == {}
    assert calc.bilans_annuels([], 49.2583) == {}


def test_statistiques_reference_calculees_a_la_main():
    # totaux annuels 10, 20, 30 : moyenne 20 ; écarts -10, 0, +10 ; (100 + 0 + 100) / (3 - 1) = 100 ; racine = 10
    # (un écart-type « de population » diviserait par 3 et donnerait 8.16 : ce serait faux)
    assert calc.statistiques_reference({1991: 10.0, 1992: 20.0, 1993: 30.0}) == \
        {"bilan_moyen_mm": 20.0, "ecart_type_mm": 10.0, "nb_annees": 3}


def test_statistiques_reference_de_bout_en_bout():
    # totaux 15, 20, 30 : moyenne 21.666... -> 21.67 ; écarts -6.667, -1.667, +8.333 ;
    # (44.44 + 2.78 + 69.44) / 2 = 58.33 ; racine = 7.6376 -> 7.64
    serie = [jour_pluie("1991-06-01", 10.0), jour_pluie("1991-06-02", 5.0), jour_pluie("1992-06-01", 20.0),
             jour_pluie("1993-06-01", 30.0)]
    assert calc.statistiques_reference(calc.bilans_annuels(serie, 49.2583)) == \
        {"bilan_moyen_mm": 21.67, "ecart_type_mm": 7.64, "nb_annees": 3}


def test_la_moyenne_de_reference_est_la_valeur_de_l_indicateur_a_l_horizon_reference():
    # La référence stockée et le bilan calculé pour un horizon doivent se calculer de la même façon :
    # sinon l'aggravation serait fausse dès le départ. Ici 3 années, des températures qui donnent une ET0 non nulle,
    # un jour sans pluie renseignée (ignoré) : les deux moyennes doivent être identiques.
    serie = [jour("1991-06-01", t_min=10.0, t_max=24.0, precip=3.0), jour("1991-06-02", t_min=11.0, t_max=26.0, precip=0.0),
             jour("1992-07-10", t_min=14.0, t_max=31.0, precip=12.5), jour("1992-07-11", t_min=13.0, t_max=29.0, precip=None),
             jour("1993-08-05", t_min=16.0, t_max=33.0, precip=0.0), jour("1993-08-06", t_min=15.0, t_max=30.0, precip=1.2)]
    r = appeler(serie, "vigne", "bilan_hydrique", horizon="reference")
    stats = calc.statistiques_reference(calc.bilans_annuels(serie, 49.2583))
    assert stats["nb_annees"] == r["nb_annees"] == 3
    assert abs(stats["bilan_moyen_mm"] - r["valeur"]) <= 0.011, (stats, r["valeur"])


def test_statistiques_reference_avec_une_seule_annee_donne_none():
    assert calc.statistiques_reference({1991: 10.0}) is None
    assert calc.statistiques_reference({}) is None


# ======================================================================================
# Conformité au contrat : champs, types, unités (partie B) et codes d'erreur (partie D)
# ======================================================================================
CHAMPS_PARTIE_B = {"id_session", "id_utilisateur", "code_insee", "id_culture", "horizon", "modele",
                   "periode", "indicateur", "valeur", "unite", "verdict", "facteur_limitant", "nb_annees",
                   "nb_jours_ignores"}
UNITES_PARTIE_B = {"jours_gel": "jours", "gdd": "°C·j", "stress_thermique": "jours",
                   "bilan_hydrique": "mm", "viabilite": None}
CODES_ERREUR_PARTIE_D = {"IDENTITE_MANQUANTE", "INDICATEUR_INCONNU", "HORIZON_INCONNU", "CULTURE_INCONNUE",
                         "MODELE_INCONNU", "COMMUNE_INCONNUE", "SERIE_VIDE", "SERIE_INVALIDE",
                         "DONNEES_INSUFFISANTES"}


def test_contrat_resultat_champs_types_et_unites():
    serie = [jour("2050-06-20", t_min=12.0, t_max=25.0, precip=3.0),
             jour("2050-06-21", t_min=11.0, t_max=24.0, precip=0.0)]
    identite = {"id_session": "abc123", "id_utilisateur": "u42"}
    for indicateur in ("jours_gel", "gdd", "stress_thermique", "bilan_hydrique", "viabilite"):
        r = appeler(serie, "vigne", indicateur, identite=identite)
        assert "erreur" not in r, f"{indicateur} : {r}"
        assert set(r) == CHAMPS_PARTIE_B, f"{indicateur} : champs {sorted(set(r) ^ CHAMPS_PARTIE_B)} en trop ou manquants"
        for champ in ("id_session", "id_utilisateur", "code_insee", "id_culture", "horizon", "modele", "periode"):
            assert isinstance(r[champ], str), f"{indicateur} : {champ} doit être un texte, obtenu {r[champ]!r}"
        assert (r["id_session"], r["id_utilisateur"]) == ("abc123", "u42"), "l'identité doit être recopiée"
        assert (r["code_insee"], r["id_culture"], r["horizon"], r["modele"]) == ("51454", "vigne", "2050", MODELE)
        assert r["periode"] == "2041-2050"
        assert r["indicateur"] == indicateur
        assert r["unite"] == UNITES_PARTIE_B[indicateur], f"{indicateur} : unité {r['unite']!r}"
        if indicateur == "viabilite":
            assert r["valeur"] is None, "viabilite : valeur doit être null"
        else:
            assert isinstance(r["valeur"], float), f"{indicateur} : valeur doit être un nombre décimal"
        assert r["verdict"] in ("viable", "a_risque", "non_viable"), f"{indicateur} : verdict {r['verdict']!r}"
        # facteur_limitant (décision 12) : toujours présent ; une LISTE pour la viabilité, null pour les 4 autres
        assert r["facteur_limitant"] == (["gdd"] if indicateur == "viabilite" else None), \
            f"{indicateur} : facteur_limitant {r['facteur_limitant']!r}"
        for champ in ("nb_annees", "nb_jours_ignores"):
            assert isinstance(r[champ], int) and not isinstance(r[champ], bool), f"{champ} doit être un entier"


def test_contrat_id_utilisateur_absent_donne_null():
    r = appeler([jour("2050-06-20")], "vigne", "jours_gel", identite={"id_session": "abc123"})
    assert r["id_utilisateur"] is None


def test_contrat_les_neuf_codes_d_erreur_et_leur_forme():
    ok = [jour("2050-06-20", t_min=12.0, t_max=25.0, precip=3.0)]
    cas = {
        "IDENTITE_MANQUANTE": lambda: appeler(ok, "vigne", "gdd", identite={"id_session": ""}),
        "INDICATEUR_INCONNU": lambda: appeler(ok, "vigne", "indicateur_bizarre"),
        "HORIZON_INCONNU": lambda: appeler(ok, "vigne", "gdd", horizon="2080"),
        "CULTURE_INCONNUE": lambda: appeler(ok, "riz", "gdd"),
        "MODELE_INCONNU": lambda: appeler(ok, "vigne", "gdd", modele="FAUX_MODELE"),
        "COMMUNE_INCONNUE": lambda: appeler([jour("2050-06-20", code_insee="99999")], "vigne", "gdd"),
        "SERIE_VIDE": lambda: appeler([], "vigne", "gdd"),
        "SERIE_INVALIDE": lambda: appeler([jour("2050-06-20"), jour("2050-06-20")], "vigne", "gdd"),   # date en double
        "DONNEES_INSUFFISANTES": lambda: appeler(
            [jour("2050-06-20", t_min=None), jour("2050-06-21", t_min=None), jour("2050-06-22")], "vigne", "jours_gel"),
    }
    assert set(cas) == CODES_ERREUR_PARTIE_D
    for code, appel in cas.items():
        r = appel()
        assert set(r) == {"erreur", "message"}, f"{code} : un objet d'erreur doit avoir exactement erreur + message, obtenu {r}"
        assert r["erreur"] == code, f"attendu {code}, obtenu {r['erreur']}"
        assert isinstance(r["message"], str) and r["message"], f"{code} : le message doit être un texte non vide"


def test_contrat_serie_invalide_les_trois_cas():
    deux_communes = [jour("2050-06-20"), jour("2050-06-21", code_insee="01001")]
    date_en_double = [jour("2050-06-20"), jour("2050-06-20")]
    mauvais_format = [jour("20/06/2050")]
    for serie in (deux_communes, date_en_double, mauvais_format):
        verifier_erreur(appeler(serie, "vigne", "gdd"), "SERIE_INVALIDE")


def test_contrat_serie_hors_periode_et_fenetre():
    # une seule ligne datée du 2020-04-10 avec l'horizon 2050 (2041-2050) -> SERIE_VIDE
    verifier_erreur(appeler([jour("2020-04-10", t_min=-5.0)], "vigne", "jours_gel"), "SERIE_VIDE")
    # une ligne de décembre 2050 (hors fenêtre avril-octobre) -> SERIE_VIDE aussi
    verifier_erreur(appeler([jour("2050-12-10", t_min=-5.0)], "vigne", "jours_gel"), "SERIE_VIDE")


def test_contrat_cles_absentes_traitees_comme_manquantes():
    # le contrat demande null pour une mesure manquante ; une clé absente ne doit pas faire planter le calcul
    serie = [{"code_insee": "51454", "date": "2050-04-10", "t_min": -5.0},
             {"code_insee": "51454", "date": "2050-04-11", "t_min": -3.0}]
    verifier(appeler(serie, "vigne", "jours_gel"), valeur=2.0, nb_jours_ignores=0)


if __name__ == "__main__":
    print("Tests de calcul_indicateurs.py\n")
    sys.exit(lancer(globals()))
