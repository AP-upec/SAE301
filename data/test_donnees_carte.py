"""
Tests des données de carte — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S50, Arthy)

Lancer :   python test_donnees_carte.py        (ou, depuis la racine : python data/test_donnees_carte.py)
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = au moins un échec).

Pas besoin de MySQL : une base SQLite en mémoire reproduit les cinq tables du schéma en étoile
(DimsBase choisit tout seul le marqueur « ? » pour SQLite). Ce qui est vérifié :
  - la jointure en étoile et ses filtres (culture, horizon, modèle, coordonnées) ;
  - les codes INSEE à 5 caractères, « 05023 » compris ;
  - qu'aucune donnée de session ne sort vers la carte (RGPD) ;
  - le regroupement par commune : fourchette entre modèles, pire verdict, facteur limitant, commune non calculée.
"""
import sqlite3
import sys

from acces_base import DimsBase
from donnees_carte import (agreger_par_commune, preparer_donnees_carte, preparer_carte_avant_apres,
                           resumer_bascule)
from executeur_tests import lancer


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
        INSERT INTO Dim_Commune VALUES ('05023', 'Briançon', 44.9, 6.64), ('51454', 'Reims', 49.2583, 4.0317),
                                       ('31555', 'Toulouse', 43.6, 1.44), ('99999', 'SansGPS', NULL, NULL);
        INSERT INTO Dim_Modele VALUES (1, 'MRI_AGCM3_2_S'), (2, 'HiRAM_SIT_HR');
        INSERT INTO Dim_Temps VALUES (1, 'reference', 1991, 2020), (4, '2050', 2041, 2050);
    """)
    return c


SESSION_PRECALCUL = "precalcul-carte"       # la carte ne lit que les résultats précalculés, jamais ceux d'un visiteur


def ajouter(c, insee, modele, indicateur, valeur, verdict, culture=1, temps=4, unite="jours",
            session=SESSION_PRECALCUL):
    c.execute("INSERT INTO Fact_Indicateur (id_session, id_utilisateur, code_insee, id_culture, id_modele, id_temps,"
              " indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores)"
              " VALUES (?, 'utilisateur-x', ?, ?, ?, ?, ?, ?, ?, ?, 10, 0)",
              (session, insee, culture, modele, temps, indicateur, valeur, unite, verdict))


def jeu_complet():
    """Briançon : 2 modèles d'accord (viable). Reims : 2 modèles en désaccord (viable / non_viable, le gel limite)."""
    c = base_de_test()
    for modele in (1, 2):
        ajouter(c, "05023", modele, "jours_gel", 0.0, "viable")
        ajouter(c, "05023", modele, "viabilite", None, "viable", unite=None)
    ajouter(c, "51454", 1, "jours_gel", 0.0, "viable")
    ajouter(c, "51454", 1, "stress_thermique", 2.0, "viable")
    ajouter(c, "51454", 1, "viabilite", None, "viable", unite=None)
    ajouter(c, "51454", 2, "jours_gel", 8.0, "non_viable")
    ajouter(c, "51454", 2, "stress_thermique", 2.0, "viable")
    ajouter(c, "51454", 2, "viabilite", None, "non_viable", unite=None)
    return c


def par_code(points):
    return {p["code_insee"]: p for p in points}


# --- La requête ---------------------------------------------------------------------------
def test_requete_filtre_culture_et_horizon():
    c = jeu_complet()
    ajouter(c, "51454", 1, "jours_gel", 1.0, "a_risque", culture=2)        # autre culture
    ajouter(c, "51454", 1, "jours_gel", 3.0, "a_risque", temps=1)          # autre horizon
    lignes = DimsBase(c).lister_donnees_carte("vigne", "2050")
    assert len(lignes) == 10, f"10 lignes attendues (Briançon 2x2 + Reims 2x3), obtenu {len(lignes)}"
    assert {l["code_culture"] for l in lignes} == {"vigne"} and {l["horizon"] for l in lignes} == {"2050"}


def test_requete_code_insee_garde_son_zero_et_ses_5_caracteres():
    lignes = DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050")
    codes = {l["code_insee"] for l in lignes}
    assert codes == {"05023", "51454"}, f"codes obtenus : {codes}"
    assert all(len(c) == 5 for c in codes)


def test_requete_code_insee_perdu_son_zero_est_remis():
    c = base_de_test()
    c.execute("INSERT INTO Dim_Commune VALUES ('5023', 'Mal saisie', 44.0, 6.0)")      # zéro perdu (ex. passage par Excel)
    ajouter(c, "5023", 1, "jours_gel", 0.0, "viable")
    assert DimsBase(c).lister_donnees_carte("vigne", "2050")[0]["code_insee"] == "05023"


def test_requete_filtre_un_modele():
    lignes = DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050", "HiRAM_SIT_HR")
    assert {l["nom_modele"] for l in lignes} == {"HiRAM_SIT_HR"} and len(lignes) == 5, len(lignes)      # Briançon 2 + Reims 3


def test_requete_ignore_les_communes_sans_coordonnees():
    c = jeu_complet()
    ajouter(c, "99999", 1, "jours_gel", 0.0, "viable")
    assert "99999" not in {l["code_insee"] for l in DimsBase(c).lister_donnees_carte("vigne", "2050")}


def test_requete_ne_sort_aucune_donnee_de_session():
    lignes = DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050")
    for ligne in lignes:
        assert "id_session" not in ligne and "id_utilisateur" not in ligne, f"fuite RGPD : {sorted(ligne)}"
        assert SESSION_PRECALCUL not in ligne.values() and "utilisateur-x" not in ligne.values()


def test_requete_ne_lit_pas_les_resultats_d_un_visiteur():
    # Toulouse a un résultat, mais enregistré par un visiteur (pas par le précalcul) : la carte ne doit pas l'afficher,
    # sinon on montrerait le choix d'une personne à tout le monde (RGPD).
    c = jeu_complet()
    ajouter(c, "31555", 1, "jours_gel", 0.0, "viable", session="secret-de-session")
    lignes = DimsBase(c).lister_donnees_carte("vigne", "2050")
    assert "31555" not in {l["code_insee"] for l in lignes}, "le résultat d'un visiteur ne doit pas apparaître"
    assert len(lignes) == 10, len(lignes)
    # et on peut demander une autre session précalculée explicitement
    assert {l["code_insee"] for l in DimsBase(c).lister_donnees_carte("vigne", "2050", id_session="secret-de-session")} \
        == {"31555"}


def test_requete_culture_ou_horizon_sans_resultat_donne_liste_vide():
    d = DimsBase(jeu_complet())
    assert d.lister_donnees_carte("olivier", "2050") == []
    assert d.lister_donnees_carte("vigne", "2030") == []


# --- Le regroupement ----------------------------------------------------------------------
def test_regroupement_un_point_par_commune():
    points = agreger_par_commune(DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050"))
    assert [p["code_insee"] for p in points] == ["05023", "51454"]
    assert all(p["nb_modeles"] == 2 and p["periode"] == "2041-2050" for p in points)


def test_regroupement_modeles_d_accord():
    p = par_code(agreger_par_commune(DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050")))["05023"]
    assert p["verdict"] == "viable" and p["verdict_min"] == "viable" and p["accord_modeles"] is True
    assert p["facteurs_limitants"] == []


def test_regroupement_fourchette_pire_verdict_et_facteur_limitant():
    p = par_code(agreger_par_commune(DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050")))["51454"]
    gel = p["indicateurs"]["jours_gel"]
    assert (gel["valeur_min"], gel["valeur_max"], gel["valeur_moy"]) == (0.0, 8.0, 4.0), gel
    assert gel["verdict"] == "non_viable" and gel["unite"] == "jours"
    assert p["verdict"] == "non_viable" and p["verdict_min"] == "viable" and p["accord_modeles"] is False
    assert p["verdicts_par_modele"] == {"HiRAM_SIT_HR": "non_viable", "MRI_AGCM3_2_S": "viable"}
    assert p["facteurs_limitants"] == ["jours_gel"], p["facteurs_limitants"]      # le stress (viable) n'est pas limitant


def test_regroupement_viabilite_n_est_pas_un_indicateur():
    p = par_code(agreger_par_commune(DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050")))["51454"]
    assert "viabilite" not in p["indicateurs"]


def test_regroupement_un_seul_modele_fourchette_reduite_a_un_point():
    p = par_code(agreger_par_commune(
        DimsBase(jeu_complet()).lister_donnees_carte("vigne", "2050", "MRI_AGCM3_2_S")))["51454"]
    gel = p["indicateurs"]["jours_gel"]
    assert gel["valeur_min"] == gel["valeur_max"] == 0.0 and p["nb_modeles"] == 1 and p["accord_modeles"] is True


def test_regroupement_valeur_manquante_ne_fausse_pas_la_fourchette():
    c = base_de_test()
    ajouter(c, "51454", 1, "gdd", None, None, unite="°C·j")
    ajouter(c, "51454", 2, "gdd", 1200.0, "viable", unite="°C·j")
    gdd = agreger_par_commune(DimsBase(c).lister_donnees_carte("vigne", "2050"))[0]["indicateurs"]["gdd"]
    assert gdd["valeur_min"] == gdd["valeur_max"] == 1200.0 and gdd["verdict"] == "viable"


def test_commune_sans_viabilite_n_a_pas_de_verdict_invente():
    c = base_de_test()
    ajouter(c, "51454", 1, "jours_gel", 0.0, "viable")                       # pas de ligne « viabilite »
    p = agreger_par_commune(DimsBase(c).lister_donnees_carte("vigne", "2050"))[0]
    assert p["verdict"] is None and p["verdict_min"] is None and p["facteurs_limitants"] == []


# --- Le point d'entrée --------------------------------------------------------------------
def test_communes_sans_resultat_sont_renvoyees_non_calculees():
    points = par_code(preparer_donnees_carte(DimsBase(jeu_complet()), "vigne", "2050"))
    assert set(points) == {"05023", "31555", "51454"}, "Toulouse (sans résultat) doit être là, SansGPS non"
    t = points["31555"]
    assert t["calcule"] is False and t["verdict"] is None and t["indicateurs"] == {}
    assert t["latitude"] == 43.6 and t["nom_culture"] == "Vigne"
    assert points["51454"]["calcule"] is True


def test_base_vide_donne_tous_les_points_non_calcules():
    points = preparer_donnees_carte(DimsBase(base_de_test()), "vigne", "2050")
    assert len(points) == 3 and all(not p["calcule"] for p in points)


# --- Carte avant / après (S51) ------------------------------------------------------------
def jeu_avant_apres():
    """Un seul modèle, deux horizons. Reims : viable -> non_viable (dégradé). Briançon : non_viable des deux côtés
    (stable). Dijon : a_risque -> viable (amélioré). Toulouse : aucun résultat."""
    c = base_de_test()
    c.execute("INSERT INTO Dim_Commune VALUES ('21231', 'Dijon', 47.32, 5.04)")
    donnees = [("51454", 1, "viable", 0.0, "viable", 1, "non_viable", 8.0),
               ("05023", 1, "non_viable", 9.0, "non_viable", 1, "non_viable", 12.0),
               ("21231", 1, "a_risque", 2.0, "viable", 1, "viable", 0.0)]
    for insee, modele, v_avant, gel_avant, _, _, v_apres, gel_apres in donnees:
        ajouter(c, insee, modele, "jours_gel", gel_avant, v_avant, temps=1)
        ajouter(c, insee, modele, "viabilite", None, v_avant, temps=1, unite=None)
        ajouter(c, insee, modele, "jours_gel", gel_apres, v_apres, temps=4)
        ajouter(c, insee, modele, "viabilite", None, v_apres, temps=4, unite=None)
    return c


def test_avant_apres_degrade_stable_ameliore():
    points = par_code(preparer_carte_avant_apres(DimsBase(jeu_avant_apres()), "vigne"))
    assert points["51454"]["evolution"] == "degrade" and points["51454"]["bascule"] is True
    assert points["05023"]["evolution"] == "stable" and points["05023"]["bascule"] is False
    assert points["21231"]["evolution"] == "ameliore" and points["21231"]["bascule"] is False
    assert points["51454"]["verdict_avant"] == "viable" and points["51454"]["verdict_apres"] == "non_viable"


def test_avant_apres_difference_par_indicateur():
    gel = par_code(preparer_carte_avant_apres(DimsBase(jeu_avant_apres()), "vigne"))["51454"]["variations"]["jours_gel"]
    assert (gel["valeur_avant"], gel["valeur_apres"], gel["difference"]) == (0.0, 8.0, 8.0), gel
    assert gel["unite"] == "jours" and gel["verdict_avant"] == "viable" and gel["verdict_apres"] == "non_viable"


def test_avant_apres_commune_sans_resultat_pas_de_verdict_invente():
    t = par_code(preparer_carte_avant_apres(DimsBase(jeu_avant_apres()), "vigne"))["31555"]
    assert t["evolution"] is None and t["bascule"] is False and t["complet"] is False
    assert t["verdict_avant"] is None and t["verdict_apres"] is None


def test_avant_apres_un_seul_horizon_calcule_donne_incomplet():
    c = base_de_test()
    ajouter(c, "51454", 1, "viabilite", None, "viable", temps=1, unite=None)       # rien en 2050
    reims = par_code(preparer_carte_avant_apres(DimsBase(c), "vigne"))["51454"]
    assert reims["evolution"] is None and reims["verdict_avant"] == "viable" and reims["verdict_apres"] is None


def test_avant_apres_modeles_differents_signales_non_comparables():
    c = jeu_avant_apres()
    ajouter(c, "51454", 2, "viabilite", None, "viable", temps=4, unite=None)       # 2e modèle seulement en 2050
    points = par_code(preparer_carte_avant_apres(DimsBase(c), "vigne"))
    assert points["51454"]["modeles_comparables"] is False, "1 modèle avant, 2 après : comparaison déséquilibrée"
    assert points["05023"]["modeles_comparables"] is True
    un_modele = par_code(preparer_carte_avant_apres(DimsBase(c), "vigne", nom_modele="MRI_AGCM3_2_S"))
    assert un_modele["51454"]["modeles_comparables"] is True


def test_avant_apres_resume_pour_la_legende():
    points = preparer_carte_avant_apres(DimsBase(jeu_avant_apres()), "vigne")
    assert resumer_bascule(points) == {"degrade": 1, "stable": 1, "ameliore": 1, "incomplet": 1}


if __name__ == "__main__":
    sys.exit(lancer(globals()))
