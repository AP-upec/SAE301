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
from datetime import date, timedelta

from chaine import calculer_et_enregistrer, calculer_fourchette
from executeur_tests import lancer
from test_calcul_indicateurs import DIMS, MODELE, DimsTest, dims_avec_reference, jour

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


def lancer_chaine(serie=SERIE, culture="vigne", id_session="a" * 32, id_utilisateur=None, enregistrer=None,
                  dims=DIMS):
    enregistreur = enregistrer or Enregistreur()
    resultats = calculer_et_enregistrer(serie, culture, "2050", MODELE, id_session, id_utilisateur,
                                        dims=dims, enregistrer=enregistreur)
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


# Un jour sans écart de température (t_max = t_min) : ET0 = 0, donc le bilan hydrique vaut exactement la pluie.
SERIE_BILAN = [jour("2049-06-01", t_min=15.0, t_max=15.0, precip=3.0)]


def _ligne_bilan(enregistreur):
    lignes = [ligne for ligne in enregistreur.lignes if ligne["indicateur"] == "bilan_hydrique"]
    assert len(lignes) == 1, lignes
    return lignes[0]


def test_bilan_hydrique_enregistre_avec_le_verdict_en_ecarts_types():
    # bilan = 3.0 mm. Référence de Reims dans DIMS : -300 mm, écart-type 40 mm.
    # aggravation = -300 - 3 = -303 mm (plus humide que la référence)  ->  viable
    resultats, enregistreur = lancer_chaine(serie=SERIE_BILAN)
    ligne = _ligne_bilan(enregistreur)
    assert (ligne["valeur"], ligne["unite"], ligne["verdict"]) == (3.0, "mm", "viable"), ligne
    assert resultats["bilan_hydrique"]["verdict"] == "viable", resultats["bilan_hydrique"]


def test_bilan_hydrique_aggrave_par_rapport_a_la_reference_est_enregistre_non_viable():
    # référence +33 mm, écart-type 10 mm ; bilan 3.0 mm : aggravation 30 mm = 3 σ > 1,5 σ  ->  non_viable
    resultats, enregistreur = lancer_chaine(serie=SERIE_BILAN, dims=dims_avec_reference(33.0, 10.0))
    assert _ligne_bilan(enregistreur)["verdict"] == "non_viable"
    assert resultats["bilan_hydrique"]["verdict"] == "non_viable"


def test_un_seul_indicateur_demande():
    enregistreur = Enregistreur()
    resultats = calculer_et_enregistrer(SERIE, "vigne", "2050", MODELE, "b" * 32, dims=DIMS,
                                        enregistrer=enregistreur, indicateurs=("jours_gel",))
    assert list(resultats) == ["jours_gel"] and len(enregistreur.lignes) == 1 and resultats["jours_gel"]["valeur"] == 1.0


# ======================================================================================
# calculer_fourchette : les 2 modèles du contrat (décisions 11, 13 et 14)
# ======================================================================================
MRI, CMCC = "MRI_AGCM3_2_S", "CMCC_CM2_VHR4"


def dims_deux_modeles(ref_mri=(-300.0, 40.0), ref_cmcc=(-300.0, 40.0), communes_en_plus=()):
    """Dimensions de test : la référence du bilan de Reims pour chaque modèle (None = ligne absente)."""
    dims = DimsTest()
    dims.REFERENCES_BILAN = {("51454", modele): {"bilan_moyen_mm": ref[0], "ecart_type_mm": ref[1]}
                             for modele, ref in ((MRI, ref_mri), (CMCC, ref_cmcc)) if ref is not None}
    dims.COMMUNES = {**DimsTest.COMMUNES, **{code: {"latitude": 43.6} for code in communes_en_plus}}
    return dims


def serie_estivale(nb_jours_de_gel):
    """`nb_jours_de_gel` jours d'avril à -3.0, puis 90 jours (1er juin -> 29 août) à 20 / 30, sans pluie (2050).
    vigne : jours_gel = nb_jours_de_gel ; gdd = 90 x 15 = 1350 (viable) ; stress 0 ; bilan hydrique entre -445 et -449 mm."""
    serie = [jour(f"2050-04-{j:02d}", t_min=-3.0, t_max=5.0) for j in range(10, 10 + nb_jours_de_gel)]
    premier = date(2050, 6, 1)
    return serie + [jour((premier + timedelta(days=n)).isoformat(), t_min=20.0, t_max=30.0, precip=0.0)
                    for n in range(90)]


# Série « calme » : aucun jour de gel (jours_gel = 0.0, viable), gdd 10.0 (non_viable), aucun jour de stress
SERIE_CALME = [jour("2049-07-15", t_min=15.0, t_max=25.0)]


def lancer_fourchette(serie_mri=SERIE, serie_cmcc=SERIE, dims=None, series=None, enregistrer=None):
    enregistreur = enregistrer or Enregistreur()
    series = series or {MRI: serie_mri, CMCC: serie_cmcc}
    resultats = calculer_fourchette(series, "vigne", "2050", "c" * 32, dims=dims or dims_deux_modeles(),
                                    enregistrer=enregistreur)
    return resultats, enregistreur


def test_fourchette_les_2_modeles_d_accord():
    resultats, _ = lancer_fourchette()                       # la même série pour les 2 modèles
    assert tuple(resultats) == LES_CINQ, tuple(resultats)
    gel = resultats["jours_gel"]
    assert (gel["min"], gel["max"], gel["verdict"], gel["accord"], gel["unite"]) == (1.0, 1.0, "a_risque", True, "jours"), gel
    assert gel["facteur_limitant"] is None
    assert set(gel) == {"indicateur", "unite", "min", "max", "verdict", "accord", "facteur_limitant", "par_modele"}, set(gel)


def test_fourchette_desaccord_verdict_le_plus_defavorable_et_min_max():
    # MRI : 1.0 jour de gel (a_risque) ; CMCC : 0.0 (viable)  ->  fourchette 0.0 à 1.0, verdict a_risque, pas d'accord
    resultats, _ = lancer_fourchette(serie_mri=SERIE, serie_cmcc=SERIE_CALME)
    gel = resultats["jours_gel"]
    assert (gel["min"], gel["max"], gel["verdict"], gel["accord"]) == (0.0, 1.0, "a_risque", False), gel
    assert list(gel["par_modele"]) == [MRI, CMCC]
    assert gel["par_modele"][MRI]["valeur"] == 1.0 and gel["par_modele"][MRI]["modele"] == MRI
    assert gel["par_modele"][CMCC]["valeur"] == 0.0 and gel["par_modele"][CMCC]["modele"] == CMCC
    assert gel["par_modele"][CMCC]["verdict"] == "viable"


def test_fourchette_le_plus_defavorable_ne_depend_pas_de_l_ordre_des_modeles():
    resultats, _ = lancer_fourchette(serie_mri=SERIE_CALME, serie_cmcc=SERIE)       # MRI viable, CMCC a_risque
    gel = resultats["jours_gel"]
    assert (gel["min"], gel["max"], gel["verdict"], gel["accord"]) == (0.0, 1.0, "a_risque", False), gel


def test_fourchette_un_verdict_null_donne_le_verdict_de_l_autre_modele_sans_accord():
    # bilan 3.0 mm ; MRI : référence +33 mm, σ 10 -> non_viable ; CMCC : aucune ligne de référence -> verdict null
    dims = dims_deux_modeles(ref_mri=(33.0, 10.0), ref_cmcc=None)
    resultats, _ = lancer_fourchette(serie_mri=SERIE_BILAN, serie_cmcc=SERIE_BILAN, dims=dims)
    bilan = resultats["bilan_hydrique"]
    assert (bilan["verdict"], bilan["accord"], bilan["min"], bilan["max"]) == ("non_viable", False, 3.0, 3.0), bilan
    assert bilan["par_modele"][CMCC]["verdict"] is None


def test_fourchette_viabilite_facteur_limitant_du_modele_le_plus_defavorable():
    # MRI (SERIE) : non_viable à cause du gdd seul. CMCC (estivale, 2 jours de gel, référence -390 / σ 60) :
    #   jours_gel 2.0 a_risque ; gdd 1350 viable ; stress viable ; bilan -445.66 : aggravation 55.66 mm, entre 45 et 90 -> a_risque
    #   donc viabilité CMCC : a_risque, à cause de jours_gel ET bilan_hydrique.
    dims = dims_deux_modeles(ref_cmcc=(-390.0, 60.0))
    resultats, _ = lancer_fourchette(serie_mri=SERIE, serie_cmcc=serie_estivale(2), dims=dims)
    viabilite = resultats["viabilite"]
    assert (viabilite["min"], viabilite["max"], viabilite["unite"]) == (None, None, None), viabilite
    assert (viabilite["verdict"], viabilite["accord"]) == ("non_viable", False), viabilite
    assert viabilite["facteur_limitant"] == ["gdd"], viabilite["facteur_limitant"]
    cmcc = viabilite["par_modele"][CMCC]
    assert (cmcc["verdict"], cmcc["facteur_limitant"]) == ("a_risque", ["jours_gel", "bilan_hydrique"]), cmcc


def test_fourchette_viabilite_facteur_limitant_reunit_les_responsables_des_modeles_au_meme_verdict():
    # MRI : non_viable à cause du gdd. CMCC (4 jours de gel) : non_viable à cause de jours_gel (gdd viable).
    # Les 2 modèles ont le pire verdict : on réunit ["gdd"] et ["jours_gel"], dans l'ordre des indicateurs.
    dims = dims_deux_modeles(ref_cmcc=(-390.0, 60.0))
    resultats, _ = lancer_fourchette(serie_mri=SERIE, serie_cmcc=serie_estivale(4), dims=dims)
    viabilite = resultats["viabilite"]
    assert (viabilite["verdict"], viabilite["accord"]) == ("non_viable", True), viabilite
    assert viabilite["facteur_limitant"] == ["jours_gel", "gdd"], viabilite["facteur_limitant"]


def test_fourchette_viabilite_sans_responsable_quand_tout_est_viable():
    # olivier : pas de verdict gdd ; un jour doux + un jour d'hiver sans gel (son gel se compte de novembre à mars,
    # décision 16 du contrat) -> tout est viable pour les 2 modèles
    serie = [jour("2050-06-20", t_min=12.0, t_max=25.0, precip=3.0), jour("2050-01-15", t_min=0.0, t_max=8.0)]
    enregistreur = Enregistreur()
    resultats = calculer_fourchette({MRI: serie, CMCC: serie}, "olivier", "2050", "c" * 32,
                                    dims=dims_deux_modeles(), enregistrer=enregistreur)
    assert (resultats["viabilite"]["verdict"], resultats["viabilite"]["facteur_limitant"]) == ("viable", None)


def test_fourchette_enregistre_une_ligne_par_modele_et_par_indicateur():
    _, enregistreur = lancer_fourchette(serie_mri=SERIE, serie_cmcc=SERIE_CALME)
    assert len(enregistreur.lignes) == 10, len(enregistreur.lignes)
    assert {(l["nom_modele"], l["indicateur"]) for l in enregistreur.lignes} == \
        {(m, i) for m in (MRI, CMCC) for i in LES_CINQ}
    assert {l["id_session"] for l in enregistreur.lignes} == {"c" * 32}
    valeurs = {(l["nom_modele"], l["indicateur"]): l["valeur"] for l in enregistreur.lignes}
    assert valeurs[(MRI, "jours_gel")] == 1.0 and valeurs[(CMCC, "jours_gel")] == 0.0, "chaque modèle garde SA valeur"


def test_fourchette_modeles_invalides_n_enregistre_rien():
    for series in ({MRI: SERIE}, {MRI: SERIE, "NICAM16_8S": SERIE}, {MRI: SERIE, CMCC: SERIE, "NICAM16_8S": SERIE},
                   {}, None, [SERIE, SERIE]):
        enregistreur = Enregistreur()
        resultat = calculer_fourchette(series, "vigne", "2050", "c" * 32, dims=dims_deux_modeles(),
                                       enregistrer=enregistreur)
        assert resultat["erreur"] == "MODELES_INVALIDES" and "message" in resultat, (series, resultat)
        assert enregistreur.lignes == [], series


def test_fourchette_un_modele_en_erreur_sur_un_indicateur():
    # CMCC : la température minimale manque -> jours_gel, gdd et bilan_hydrique sont inutilisables (DONNEES_INSUFFISANTES),
    # mais pas stress_thermique (il n'utilise que t_max). Rien n'est enregistré pour un indicateur en erreur.
    serie_cmcc = [jour("2049-07-15", t_min=None, t_max=36.0)]
    resultats, enregistreur = lancer_fourchette(serie_mri=SERIE, serie_cmcc=serie_cmcc)
    for indicateur in ("jours_gel", "gdd", "bilan_hydrique", "viabilite"):
        r = resultats[indicateur]
        assert r["erreur"] == "DONNEES_INSUFFISANTES" and CMCC in r["message"] and MRI not in r["message"], (indicateur, r)
    assert "erreur" not in resultats["stress_thermique"], resultats["stress_thermique"]
    assert [(l["nom_modele"], l["indicateur"]) for l in enregistreur.lignes] == \
        [(MRI, "stress_thermique"), (CMCC, "stress_thermique")], enregistreur.lignes


def test_fourchette_deux_series_de_communes_differentes_est_refusee():
    dims = dims_deux_modeles(communes_en_plus=("31555",))
    toulouse = [jour("2049-04-10", t_min=-3.0, t_max=5.0, code_insee="31555")]
    enregistreur = Enregistreur()
    resultat = calculer_fourchette({MRI: SERIE, CMCC: toulouse}, "vigne", "2050", "c" * 32,
                                   dims=dims, enregistrer=enregistreur)
    assert resultat.get("erreur") == "SERIE_INVALIDE" and "même commune" in resultat["message"], resultat
    assert enregistreur.lignes == []


def test_fourchette_un_echec_d_enregistrement_remonte_a_l_appelant():
    def enregistrer_qui_echoue(**champs):
        raise RuntimeError("base indisponible")
    try:
        lancer_fourchette(enregistrer=enregistrer_qui_echoue)
    except RuntimeError as e:
        assert "base indisponible" in str(e)
    else:
        raise AssertionError("l'échec d'enregistrement a été avalé en silence")


def test_repli_un_seul_modele_disponible_avec_calculer_et_enregistrer():
    # décision 14 : si l'API échoue pour CMCC, DEV appelle calculer_et_enregistrer avec la série de MRI seulement.
    enregistreur = Enregistreur()
    resultats = calculer_et_enregistrer(SERIE, "vigne", "2050", MRI, "c" * 32, dims=dims_deux_modeles(),
                                        enregistrer=enregistreur)
    assert tuple(resultats) == LES_CINQ and all("erreur" not in r for r in resultats.values())
    assert len(enregistreur.lignes) == 5 and {l["nom_modele"] for l in enregistreur.lignes} == {MRI}
    assert all("min" not in r and "accord" not in r for r in resultats.values()), "pas de fourchette dans ce cas"


if __name__ == "__main__":
    print("Tests de chaine.py\n")
    sys.exit(lancer(globals()))
