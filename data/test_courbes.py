"""
Tests des courbes d'évolution — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S50, Jade)

Lancer :   python test_courbes.py        (ou, depuis la racine : python data/test_courbes.py)
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = au moins un échec).

Pas besoin de MySQL : une base SQLite en mémoire reproduit les cinq tables du schéma en étoile.
Les valeurs sont écrites à la main. Jeu de base (Reims, vigne, indicateur « gdd », session du précalcul) :

    horizon     MRI_AGCM3_2_S (verdict)      CMCC_CM2_VHR4 (verdict)
    reference   1100.0 (non_viable)          1150.0 (non_viable)
    2030        1200.0 (non_viable)          1250.0 (a_risque)
    2040        1300.0 (viable)              1250.0 (a_risque)
    2050        1400.0 (viable)              1500.0 (viable)

Ce qu'on attend, par exemple pour 2030 : min 1200.0, max 1250.0, verdict « non_viable » (le plus défavorable des
deux), accord False (les deux verdicts diffèrent).
"""
import sqlite3
import sys

from courbes import (HORIZONS, ID_SESSION_PRECALCUL, construire_courbe, preparer_courbe, preparer_courbes)
from executeur_tests import lancer

MRI, CMCC, AUTRE = "MRI_AGCM3_2_S", "CMCC_CM2_VHR4", "HiRAM_SIT_HR"
ID_VISITEUR = "0123456789abcdef0123456789abcdef"
IDS_TEMPS = {"reference": 1, "2030": 2, "2040": 3, "2050": 4}


def base_de_test():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE Dim_Culture (id_culture INTEGER PRIMARY KEY, code_culture TEXT, nom_culture TEXT);
        CREATE TABLE Dim_Commune (code_insee TEXT PRIMARY KEY, nom_commune TEXT, latitude REAL, longitude REAL);
        CREATE TABLE Dim_Modele (id_modele INTEGER PRIMARY KEY, nom_modele TEXT);
        CREATE TABLE Dim_Temps (id_temps INTEGER PRIMARY KEY, horizon TEXT, annee_debut INT, annee_fin INT);
        CREATE TABLE Fact_Indicateur (id_fait INTEGER PRIMARY KEY, id_session TEXT, id_utilisateur TEXT,
            code_insee TEXT, id_culture INT, id_modele INT, id_temps INT, indicateur TEXT, valeur REAL,
            unite TEXT, verdict TEXT, nb_annees INT, nb_jours_ignores INT);
        INSERT INTO Dim_Culture VALUES (1, 'vigne', 'Vigne'), (2, 'mais_grain', 'Maïs grain');
        INSERT INTO Dim_Commune VALUES ('51454', 'Reims', 49.2583, 4.0317), ('05023', 'Briançon', 44.9, 6.64);
        INSERT INTO Dim_Modele VALUES (1, 'MRI_AGCM3_2_S'), (2, 'CMCC_CM2_VHR4'), (3, 'HiRAM_SIT_HR');
        INSERT INTO Dim_Temps VALUES (1, 'reference', 1991, 2020), (2, '2030', 2021, 2030),
                                     (3, '2040', 2031, 2040), (4, '2050', 2041, 2050);
    """)
    return c


def ajouter(c, horizon, modele, valeur, verdict, *, insee="51454", culture=1, indicateur="gdd", unite="°C·j",
            session=ID_SESSION_PRECALCUL, utilisateur=None, nb_annees=10, ignores=0):
    id_modele = {MRI: 1, CMCC: 2, AUTRE: 3}[modele]
    c.execute("INSERT INTO Fact_Indicateur (id_session, id_utilisateur, code_insee, id_culture, id_modele, id_temps,"
              " indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
              (session, utilisateur, insee, culture, id_modele, IDS_TEMPS[horizon], indicateur, valeur, unite,
               verdict, nb_annees, ignores))


JEU = [("reference", MRI, 1100.0, "non_viable"), ("reference", CMCC, 1150.0, "non_viable"),
       ("2030", MRI, 1200.0, "non_viable"), ("2030", CMCC, 1250.0, "a_risque"),
       ("2040", MRI, 1300.0, "viable"), ("2040", CMCC, 1250.0, "a_risque"),
       ("2050", MRI, 1400.0, "viable"), ("2050", CMCC, 1500.0, "viable")]


def jeu_complet(**options):
    c = base_de_test()
    for horizon, modele, valeur, verdict in JEU:
        ajouter(c, horizon, modele, valeur, verdict, **options)
    return c


def point(courbe, horizon):
    return next(p for p in courbe["points"] if p["horizon"] == horizon)


# --- Une courbe complète ------------------------------------------------------------------------------
def test_courbe_complete_les_4_horizons_dans_l_ordre_des_periodes():
    courbe = preparer_courbe(jeu_complet(), "51454", "vigne", "gdd")
    assert [p["horizon"] for p in courbe["points"]] == ["reference", "2030", "2040", "2050"]
    assert [p["periode"] for p in courbe["points"]] == ["1991-2020", "2021-2030", "2031-2040", "2041-2050"]
    assert courbe["complet"] is True and courbe["horizons_manquants"] == [] and courbe["calcule"] is True


def test_courbe_identite_de_la_commune_et_de_la_culture():
    courbe = preparer_courbe(jeu_complet(), "51454", "vigne", "gdd")
    assert (courbe["code_insee"], courbe["nom_commune"]) == ("51454", "Reims")
    assert (courbe["code_culture"], courbe["nom_culture"]) == ("vigne", "Vigne")
    assert (courbe["indicateur"], courbe["unite"]) == ("gdd", "°C·j")
    assert courbe["modeles"] == [MRI, CMCC]


def test_fourchette_min_max_et_valeur_de_chaque_modele():
    courbe = preparer_courbe(jeu_complet(), "51454", "vigne", "gdd")
    attendu = {"reference": (1100.0, 1150.0), "2030": (1200.0, 1250.0), "2040": (1250.0, 1300.0),
               "2050": (1400.0, 1500.0)}
    for horizon, (mini, maxi) in attendu.items():
        p = point(courbe, horizon)
        assert (p["min"], p["max"]) == (mini, maxi), f"{horizon} : {p['min']} / {p['max']}"
    p = point(courbe, "2040")                       # MRI 1300 (le plus haut), CMCC 1250 (le plus bas)
    assert p["par_modele"][MRI]["valeur"] == 1300.0 and p["par_modele"][CMCC]["valeur"] == 1250.0
    assert p["par_modele"][MRI]["nb_annees"] == 10 and p["par_modele"][MRI]["nb_jours_ignores"] == 0


def test_verdict_le_plus_defavorable_des_deux_modeles_et_accord():
    courbe = preparer_courbe(jeu_complet(), "51454", "vigne", "gdd")
    # reference : non_viable + non_viable -> non_viable, d'accord
    assert (point(courbe, "reference")["verdict"], point(courbe, "reference")["accord"]) == ("non_viable", True)
    # 2030 : non_viable + a_risque -> non_viable, pas d'accord
    assert (point(courbe, "2030")["verdict"], point(courbe, "2030")["accord"]) == ("non_viable", False)
    # 2040 : viable + a_risque -> a_risque, pas d'accord
    assert (point(courbe, "2040")["verdict"], point(courbe, "2040")["accord"]) == ("a_risque", False)
    # 2050 : viable + viable -> viable, d'accord
    assert (point(courbe, "2050")["verdict"], point(courbe, "2050")["accord"]) == ("viable", True)


def test_les_lignes_inserees_dans_le_desordre_sortent_dans_l_ordre():
    c = base_de_test()
    for horizon, modele, valeur, verdict in reversed(JEU):
        ajouter(c, horizon, modele, valeur, verdict)
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    assert [p["horizon"] for p in courbe["points"]] == list(HORIZONS)


# --- Données incomplètes : on ne devine jamais ----------------------------------------------------------
def test_un_seul_modele_min_egale_max_et_accord_inconnu():
    c = base_de_test()
    ajouter(c, "reference", MRI, 1100.0, "non_viable")
    ajouter(c, "2050", MRI, 1400.0, "viable")
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    p = point(courbe, "2050")
    assert (p["min"], p["max"], p["verdict"]) == (1400.0, 1400.0, "viable")
    assert p["accord"] is None and p["nb_modeles"] == 1 and p["modeles_manquants"] == [CMCC]
    assert courbe["complet"] is False, "un seul modèle : la bande d'incertitude n'est pas fiable"


def test_les_4_horizons_mais_un_seul_modele_sur_l_un_d_eux_n_est_pas_complet():
    c = base_de_test()
    for horizon, modele, valeur, verdict in JEU:
        if not (horizon == "2040" and modele == CMCC):
            ajouter(c, horizon, modele, valeur, verdict)
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    assert courbe["horizons_manquants"] == [] and len(courbe["points"]) == 4
    assert point(courbe, "2040")["nb_modeles"] == 1 and point(courbe, "2040")["accord"] is None
    assert courbe["complet"] is False


def test_horizon_sans_resultat_est_liste_comme_manquant_et_pas_invente():
    c = base_de_test()
    for horizon, modele, valeur, verdict in JEU:
        if horizon != "2040":
            ajouter(c, horizon, modele, valeur, verdict)
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    assert [p["horizon"] for p in courbe["points"]] == ["reference", "2030", "2050"]
    assert courbe["horizons_manquants"] == ["2040"] and courbe["complet"] is False


def test_aucune_donnee_la_courbe_est_vide_et_non_calculee():
    courbe = preparer_courbe(base_de_test(), "51454", "vigne", "gdd")
    assert courbe["calcule"] is False and courbe["points"] == [] and courbe["complet"] is False
    assert courbe["horizons_manquants"] == list(HORIZONS)
    assert courbe["nom_commune"] is None and courbe["unite"] is None


def test_valeurs_absentes_min_max_sur_les_modeles_qui_ont_une_valeur():
    c = base_de_test()
    ajouter(c, "2050", MRI, None, None)
    ajouter(c, "2050", CMCC, 1500.0, "viable")
    p = point(preparer_courbe(c, "51454", "vigne", "gdd"), "2050")
    assert (p["min"], p["max"], p["verdict"]) == (1500.0, 1500.0, "viable")
    assert p["nb_modeles"] == 2 and p["par_modele"][MRI]["valeur"] is None
    c2 = base_de_test()
    ajouter(c2, "2050", MRI, None, None)
    ajouter(c2, "2050", CMCC, None, None)
    p = point(preparer_courbe(c2, "51454", "vigne", "gdd"), "2050")
    assert (p["min"], p["max"], p["verdict"]) == (None, None, None)


# --- Seuls les 2 modèles du contrat comptent ------------------------------------------------------------
def test_un_troisieme_modele_present_en_base_est_ignore():
    c = jeu_complet()
    ajouter(c, "2050", AUTRE, 9999.0, "non_viable")
    p = point(preparer_courbe(c, "51454", "vigne", "gdd"), "2050")
    assert (p["min"], p["max"], p["nb_modeles"]) == (1400.0, 1500.0, 2)
    assert AUTRE not in p["par_modele"] and p["verdict"] == "viable"


def test_un_horizon_qui_n_a_que_le_troisieme_modele_n_apparait_pas():
    c = base_de_test()
    ajouter(c, "2050", AUTRE, 9999.0, "non_viable")
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    assert courbe["points"] == [] and courbe["calcule"] is False


# --- Les bons filtres : commune, culture, indicateur ----------------------------------------------------
def test_ne_melange_ni_communes_ni_cultures_ni_indicateurs():
    c = jeu_complet()
    ajouter(c, "2050", MRI, 5.0, "viable", indicateur="jours_gel", unite="jours")          # autre indicateur
    ajouter(c, "2050", MRI, 777.0, "viable", culture=2)                                    # autre culture
    ajouter(c, "2050", MRI, 888.0, "viable", insee="05023")                                # autre commune
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    p = point(courbe, "2050")
    assert (p["min"], p["max"]) == (1400.0, 1500.0), "les lignes des autres indicateurs/cultures/communes sont exclues"
    briancon = preparer_courbe(c, "05023", "vigne", "gdd")
    assert [pt["horizon"] for pt in briancon["points"]] == ["2050"] and briancon["points"][0]["min"] == 888.0


def test_le_code_insee_garde_son_zero_meme_donne_comme_un_nombre():
    c = base_de_test()
    ajouter(c, "2050", MRI, 888.0, "viable", insee="05023")
    for entree in ("05023", 5023):
        courbe = preparer_courbe(c, entree, "vigne", "gdd")
        assert courbe["code_insee"] == "05023" and courbe["calcule"] is True, entree


def test_viabilite_et_indicateur_inconnu_sont_refuses():
    for mauvais in ("viabilite", "n_importe_quoi", ""):
        try:
            preparer_courbe(base_de_test(), "51454", "vigne", mauvais)
        except ValueError as erreur:
            assert "Indicateur non traçable" in str(erreur)
        else:
            assert False, f"{mauvais!r} aurait dû être refusé"


def test_preparer_courbes_donne_les_4_indicateurs():
    c = jeu_complet()
    ajouter(c, "2050", MRI, 2.0, "a_risque", indicateur="jours_gel", unite="jours")
    toutes = preparer_courbes(c, "51454", "vigne")
    assert list(toutes) == ["jours_gel", "gdd", "stress_thermique", "bilan_hydrique"]
    assert toutes["gdd"]["complet"] is True
    assert toutes["jours_gel"]["points"][0]["min"] == 2.0 and toutes["jours_gel"]["unite"] == "jours"
    assert toutes["stress_thermique"]["calcule"] is False


# --- Sessions et vie privée (RGPD) ----------------------------------------------------------------------
def test_la_session_du_precalcul_est_celle_du_script_de_precalcul_de_la_carte():
    # scripts/precalculer_carte.py écrit avec « precalcul-carte » : si l'un change, l'autre doit changer aussi
    assert ID_SESSION_PRECALCUL == "precalcul-carte"
    c = base_de_test()
    ajouter(c, "2050", MRI, 1400.0, "viable", session="precalcul-carte")
    assert preparer_courbe(c, "51454", "vigne", "gdd")["calcule"] is True


def test_par_defaut_on_lit_le_precalcul_et_pas_les_visiteurs():
    c = jeu_complet()                                                     # précalcul
    ajouter(c, "2050", MRI, 1.0, "non_viable", session=ID_VISITEUR)       # un visiteur, valeur très différente
    p = point(preparer_courbe(c, "51454", "vigne", "gdd"), "2050")
    assert (p["min"], p["max"]) == (1400.0, 1500.0), "la valeur du visiteur ne doit pas se mélanger"


def test_on_peut_lire_la_session_d_un_visiteur():
    c = jeu_complet()
    ajouter(c, "2050", MRI, 1.0, "non_viable", session=ID_VISITEUR)
    courbe = preparer_courbe(c, "51454", "vigne", "gdd", id_session=ID_VISITEUR)
    assert [p["horizon"] for p in courbe["points"]] == ["2050"]
    assert courbe["points"][0]["min"] == 1.0 and courbe["complet"] is False


def test_aucune_identite_ne_sort_dans_la_courbe():
    c = jeu_complet(utilisateur="utilisateur-secret-x")
    courbe = preparer_courbe(c, "51454", "vigne", "gdd")
    texte = repr(courbe)
    assert "utilisateur-secret-x" not in texte and ID_SESSION_PRECALCUL not in texte
    cles = set()

    def parcourir(objet):
        if isinstance(objet, dict):
            cles.update(objet)
            for valeur in objet.values():
                parcourir(valeur)
        elif isinstance(objet, list):
            for element in objet:
                parcourir(element)
    parcourir(courbe)
    assert not {k for k in cles if "session" in k or "utilisateur" in k}, cles


# --- La partie qui ne touche pas la base ----------------------------------------------------------------
def test_construire_courbe_marche_sur_des_lignes_deja_lues():
    lignes = [{"code_insee": "51454", "nom_commune": "Reims", "code_culture": "vigne", "nom_culture": "Vigne",
               "horizon": "2050", "annee_debut": 2041, "annee_fin": 2050, "nom_modele": nom, "indicateur": "gdd",
               "valeur": v, "unite": "°C·j", "verdict": "viable", "nb_annees": 10, "nb_jours_ignores": 0}
              for nom, v in ((CMCC, 1500.0), (MRI, 1400.0))]          # CMCC avant MRI : l'ordre d'entrée ne compte pas
    courbe = construire_courbe(lignes, "51454", "vigne", "gdd")
    p = courbe["points"][0]
    assert list(p["par_modele"]) == [MRI, CMCC], "l'ordre des modèles est celui du contrat"
    assert (p["min"], p["max"], p["accord"]) == (1400.0, 1500.0, True)


if __name__ == "__main__":
    print("Tests de courbes.py\n")
    sys.exit(lancer(globals()))
