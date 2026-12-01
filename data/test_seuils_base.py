"""
Tests avec la VRAIE base (AlwaysData) — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

Prérequis :
  1. un fichier .env rempli à côté de ce fichier (modèle : .env.example) ;
  2. le script SQL v2 rejoué sur la base, avec les dimensions peuplées (Dim_Culture, Dim_Commune, Dim_Modele) ;
  3. un pilote MySQL : pip install pymysql

Lancer :   python test_seuils_base.py
Résultat : une ligne par test, puis un CODE DE SORTIE (0 = tout est bon, 1 = échec, 2 = base injoignable).

Le test qui modifie un seuil le fait dans une transaction ANNULÉE (rollback), puis vérifie que la valeur
d'origine est bien revenue : la base partagée n'est jamais modifiée durablement.
"""
import sys

import acces_base
from acces_base import DimsBase
from calcul_indicateurs import calculer_indicateur
from executeur_tests import lancer

MODELE = "MRI_AGCM3_2_S"
IDENTITE = {"id_session": "test-base", "id_utilisateur": None}
CONNEXION = None          # rempli au lancement


def _serie_gel(t_min):
    return [{"code_insee": "51454", "date": "2050-04-10", "t_min": t_min, "t_max": 15.0, "t_moy": None, "precip": 0.0}]


# --- Lecture des dimensions dans la base ----------------------------------------------
def test_dimensions_vigne_alignee_avec_le_referentiel():
    # Référentiel sourcé (IFV, vérifié) : t_base 10, gdd_maturite 1300, gel -2, besoin en eau 400, stress 35, pas de plafond
    v = DimsBase(CONNEXION).lire_culture("vigne")
    assert v is not None, "la culture 'vigne' n'existe pas dans Dim_Culture"
    attendu = {"t_base_c": 10, "gdd_maturite_cj": 1300, "seuil_gel_c": -2, "besoin_eau_mm": 400,
               "seuil_stress_thermique_c": 35, "plafond_gdd_c": None}
    for cle, valeur in attendu.items():
        assert v[cle] == valeur, f"vigne.{cle} : référentiel {valeur!r}, base {v[cle]!r}"


def test_dimensions_mais_a_un_plafond_gdd_de_30():
    m = DimsBase(CONNEXION).lire_culture("mais_grain")
    assert m is not None, "la culture 'mais_grain' n'existe pas dans Dim_Culture"
    assert m["plafond_gdd_c"] == 30, f"plafond_gdd_c du maïs : attendu 30, base {m['plafond_gdd_c']!r}"


def test_dimensions_culture_inconnue_donne_none():
    assert DimsBase(CONNEXION).lire_culture("riz") is None


def test_dimensions_commune_reims_et_modele():
    dims = DimsBase(CONNEXION)
    reims = dims.lire_commune("51454")
    assert reims is not None, "la commune 51454 (Reims) n'existe pas dans Dim_Commune"
    assert abs(reims["latitude"] - 49.26) <= 0.01, f"latitude de Reims : {reims['latitude']}"
    assert dims.lire_commune("99999") is None
    assert dims.modele_existe(MODELE) is True, f"le modèle {MODELE} n'existe pas dans Dim_Modele"
    assert dims.modele_existe("FAUX_MODELE") is False


# --- Le test demandé : changer un seuil EN BASE change le résultat ------------------------
def test_changer_un_seuil_en_base_change_le_resultat():
    dims = DimsBase(CONNEXION)
    m = dims.marqueur
    ancien = dims.lire_culture("vigne")["seuil_gel_c"]
    serie = _serie_gel(ancien - 0.5)            # juste SOUS le seuil actuel : compte comme un jour de gel

    avant = calculer_indicateur(serie, "vigne", "jours_gel", "2050", MODELE, IDENTITE, dims)
    assert avant.get("valeur") == 1.0, f"avant la modification : attendu 1.0 jour de gel, obtenu {avant}"

    curseur = CONNEXION.cursor()
    try:
        # on baisse le seuil de 1 °C : la même température n'est plus « sous le seuil »
        curseur.execute(f"UPDATE Dim_Culture SET seuil_gel_c = {m} WHERE code_culture = {m}", (ancien - 1.0, "vigne"))
        pendant = calculer_indicateur(serie, "vigne", "jours_gel", "2050", MODELE, IDENTITE, dims)
        assert pendant.get("valeur") == 0.0, f"après la modification : attendu 0.0 jour de gel, obtenu {pendant}"
    finally:
        CONNEXION.rollback()                    # on annule TOUJOURS la modification
        curseur.close()

    retabli = dims.lire_culture("vigne")["seuil_gel_c"]
    if retabli != ancien:                       # filet de sécurité si la table ne supportait pas le rollback
        c = CONNEXION.cursor()
        c.execute(f"UPDATE Dim_Culture SET seuil_gel_c = {m} WHERE code_culture = {m}", (ancien, "vigne"))
        CONNEXION.commit()
        c.close()
        assert False, f"le rollback n'a pas rétabli le seuil ({retabli} au lieu de {ancien}) : seuil remis à la main"
    apres = calculer_indicateur(serie, "vigne", "jours_gel", "2050", MODELE, IDENTITE, dims)
    assert apres.get("valeur") == 1.0, f"après le rollback : attendu 1.0 jour de gel, obtenu {apres}"


# --- L'appel exact du contrat : 6 arguments, la fonction lit la base toute seule -----------
def test_appel_du_contrat_a_6_arguments_lit_la_base():
    serie = _serie_gel(-5.0)                    # -5.0 < -2 (seuil de la vigne)  ->  1 jour de gel
    r = calculer_indicateur(serie, "vigne", "jours_gel", "2050", MODELE, IDENTITE)      # PAS de dims
    assert "erreur" not in r, f"erreur : {r}"
    assert (r["valeur"], r["code_insee"], r["periode"]) == (1.0, "51454", "2041-2050"), f"résultat : {r}"


if __name__ == "__main__":
    print("Tests avec la base AlwaysData\n")
    try:
        CONNEXION = acces_base.connecter()
    except Exception as erreur:
        print(f"Connexion impossible : {type(erreur).__name__} : {erreur}")
        sys.exit(2)
    try:
        code = lancer(globals())
    finally:
        CONNEXION.close()
    sys.exit(code)
