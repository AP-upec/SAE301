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
        "olivier":    {"t_base_c": 10, "plafond_gdd_c": None, "gdd_maturite_cj": None,
                       "seuil_gel_c": -8, "seuil_stress_thermique_c": 40, "besoin_eau_mm": 300},
    }
    COMMUNES = {"51454": {"latitude": 49.2583}}          # Reims
    MODELES = {"MRI_AGCM3_2_S", "CMCC_CM2_VHR4"}

    def lire_culture(self, code):
        return self.CULTURES.get(code)

    def lire_commune(self, code):
        return self.COMMUNES.get(code)

    def modele_existe(self, nom):
        return nom in self.MODELES


DIMS = DimsTest()
MODELE = "MRI_AGCM3_2_S"
IDENTITE = {"id_session": "session-de-test", "id_utilisateur": None}


def jour(date, t_min=10.0, t_max=20.0, precip=0.0, code_insee="51454"):
    """Une ligne de la série, au format du contrat (partie A)."""
    t_moy = None if (t_min is None or t_max is None) else (t_min + t_max) / 2
    return {"code_insee": code_insee, "date": date, "t_min": t_min, "t_max": t_max,
            "t_moy": t_moy, "precip": precip}


def appeler(serie, culture, indicateur, horizon="2050", identite=IDENTITE, modele=MODELE):
    return calculer_indicateur(serie, culture, indicateur, horizon, modele, identite, DIMS)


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
    # déficit 5.13 mm, soit 1.3 % du besoin (400 mm) : <= 50 %  ->  a_risque
    r = appeler([jour("2050-06-21", t_min=12.0, t_max=25.0, precip=0.0)], "vigne", "bilan_hydrique")
    verifier(r, nb_annees=1, nb_jours_ignores=0, verdict="a_risque", unite="mm")
    assert abs(r["valeur"] - (-5.13)) <= 0.05, f"bilan attendu -5.13 (+/- 0.05), obtenu {r['valeur']}"


def test_bilan_hydrique_avec_pluie():
    # même jour, mais 20 mm de pluie : 20 - 5.13 = +14.87 mm  ->  bilan >= 0  ->  viable
    r = appeler([jour("2050-06-21", t_min=12.0, t_max=25.0, precip=20.0)], "vigne", "bilan_hydrique")
    verifier(r, verdict="viable")
    assert abs(r["valeur"] - 14.87) <= 0.05, f"bilan attendu 14.87 (+/- 0.05), obtenu {r['valeur']}"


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
    #   bilan_hydrique   : petit déficit (environ -8 mm sur 400)    -> a_risque
    # pire verdict = non_viable ; valeur et unité null ; jours ignorés : max des quatre = 0
    serie = [jour("2050-04-10", t_min=-5.0, t_max=12.0, precip=2.0),
             jour("2050-07-10", t_min=15.0, t_max=37.0, precip=0.0)]
    verifier(appeler(serie, "vigne", "viabilite"),
             indicateur="viabilite", verdict="non_viable", valeur=None, unite=None, nb_jours_ignores=0)
    verifier(appeler(serie, "vigne", "jours_gel"), valeur=1.0, verdict="a_risque")
    verifier(appeler(serie, "vigne", "gdd"), valeur=16.0, verdict="non_viable")
    verifier(appeler(serie, "vigne", "stress_thermique"), valeur=1.0, verdict="viable")
    assert appeler(serie, "vigne", "bilan_hydrique")["verdict"] == "a_risque"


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
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("jours_gel", x, v) for x in (0, 0.5, 3, 3.01)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


def test_verdict_stress_thermique_frontieres():
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("stress_thermique", x, v) for x in (5, 5.5, 15, 15.5)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


def test_verdict_gdd_frontieres():
    # vigne, maturité 1300 : viable >= 1300 ; a_risque entre 0.9 x 1300 = 1170 (compris) et 1300 ; sinon non_viable
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("gdd", x, v) for x in (1300, 1299.99, 1170, 1169.99)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


def test_verdict_bilan_hydrique_frontieres():
    # vigne, besoin 400 : viable >= 0 ; a_risque entre -0.5 x 400 = -200 (compris) et 0 ; sinon non_viable
    v = DIMS.lire_culture("vigne")
    assert [calc._verdict("bilan_hydrique", x, v) for x in (0, -0.01, -200, -200.01)] == \
        ["viable", "a_risque", "a_risque", "non_viable"]


# ======================================================================================
# Conformité au contrat : champs, types, unités (partie B) et codes d'erreur (partie D)
# ======================================================================================
CHAMPS_PARTIE_B = {"id_session", "id_utilisateur", "code_insee", "id_culture", "horizon", "modele",
                   "periode", "indicateur", "valeur", "unite", "verdict", "nb_annees", "nb_jours_ignores"}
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
