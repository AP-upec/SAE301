"""
Diagnostic : pourquoi une culture est « non viable » quelque part ? (pôle DATA)

N'écrit rien en base et ne s'y connecte pas : les communes et les cultures (seuils) sont lues dans
sql/Script_v3.sql, et la référence du bilan hydrique est recalculée à partir de la série de référence
du même modèle. Les séries passent par le même cache que verifier_modeles (24 h, 20 Mo au maximum, soit à peu
près un modèle pour les 10 communes) : le modèle reçu en dernier n'est pas redemandé à l'API, les plus anciens oui.

Lancer, depuis la racine du projet :
    python -m scripts.diagnostic_cultures                  toutes les communes, une ligne par culture
    python -m scripts.diagnostic_cultures Reims            le détail d'une commune : valeur et verdict de
                                                           chaque indicateur, pour chaque culture et horizon
    python -m scripts.diagnostic_cultures Reims CMCC_CM2_VHR4      idem avec l'autre modèle
(par défaut : le modèle MRI_AGCM3_2_S)

Si l'API refuse certains horizons (limite de demandes), le reste est calculé et les horizons manquants sont indiqués.

Lettres : V = viable, R = à risque, N = non viable, - = pas de verdict.
Entre parenthèses : l'indicateur qui bloque (le facteur limitant). gel = jours de gel, gdd = degrés-jours,
chaleur = stress thermique, eau = bilan hydrique.
"""
import re
import sys
import unicodedata
from pathlib import Path

from data.calcul_indicateurs import (INDICATEURS, bilans_annuels, calculer_indicateur,
                                     statistiques_reference)
from scripts.precalculer_references import conseil_limite, demander
from scripts.verifier_modeles import CHEMIN_SCRIPT_SQL, lire_communes_du_script

MODELE_PAR_DEFAUT = "MRI_AGCM3_2_S"
HORIZONS_ORDRE = ["reference", "2030", "2040", "2050"]
LETTRE = {"viable": "V", "a_risque": "R", "non_viable": "N", None: "-"}
NOM_COURT = {"jours_gel": "gel", "gdd": "gdd", "stress_thermique": "chaleur", "bilan_hydrique": "eau"}
CHAMPS_CULTURE = ["t_base_c", "plafond_gdd_c", "gdd_maturite_cj", "seuil_gel_c",
                  "seuil_stress_thermique_c", "besoin_eau_mm", "t_optimale_min_c", "t_optimale_max_c"]
IDENTITE = {"id_session": "diagnostic"}          # une valeur quelconque : rien n'est enregistré


def lire_cultures_du_script(chemin=CHEMIN_SCRIPT_SQL):
    """Lit les cultures de l'INSERT de Dim_Culture : {code_culture: {nom_culture, t_base_c, ...}}."""
    texte = Path(chemin).read_text(encoding="utf-8")
    debut = texte.index("INSERT INTO Dim_Culture")
    bloc = texte[texte.index("VALUES", debut):texte.index(";", debut)]
    nombre = r"(NULL|-?[\d.]+)"
    motif = r"\(\s*'(\w+)'\s*,\s*'([^']+)'\s*," + ",".join([r"\s*" + nombre] * len(CHAMPS_CULTURE)) + r"\s*\)"
    cultures = {}
    for code, nom, *valeurs in re.findall(motif, bloc):
        cultures[code] = {"nom_culture": nom,
                          **{champ: None if v == "NULL" else float(v) for champ, v in zip(CHAMPS_CULTURE, valeurs)}}
    return cultures


class DimsScript:
    """Les dimensions lues dans le script SQL (aucune base). Même interface que DimsBase (data/acces_base.py)."""

    def __init__(self, cultures, communes, references):
        self.cultures = cultures
        self.communes = {code: {"latitude": latitude} for code, _, latitude, _ in communes}
        self.references = references

    def lire_culture(self, code):
        return self.cultures.get(code)

    def lire_commune(self, code):
        return self.communes.get(code)

    def modele_existe(self, nom):
        return True

    def lire_reference_bilan(self, code_insee, nom_modele):
        return self.references.get((code_insee, nom_modele))


def _cellule(serie, culture, horizon, modele, dims):
    """Valeur et verdict des 4 indicateurs, puis viabilité et facteur limitant, pour une culture et un horizon."""
    cellule = {"horizon": horizon, "indicateurs": {}}
    for indicateur in INDICATEURS:
        r = calculer_indicateur(serie, culture, indicateur, horizon, modele, IDENTITE, dims)
        cellule["indicateurs"][indicateur] = ({"erreur": r["message"]} if "erreur" in r
                                              else {"valeur": r["valeur"], "verdict": r["verdict"]})
    v = calculer_indicateur(serie, culture, "viabilite", horizon, modele, IDENTITE, dims)
    if "erreur" in v:
        cellule.update(erreur=v["message"], verdict=None, facteur=None)
    else:
        cellule.update(verdict=v["verdict"], facteur=v["facteur_limitant"])
    return cellule


def diagnostiquer(communes, cultures, modele, obtenir_serie, erreur_api, attendre=None, pause_s=70, afficher=print):
    """Une entrée par commune : {code, nom, reference, manquants, cultures: {code_culture: [cellule par horizon]}},
    ou {code, nom, echec} si AUCUNE série n'a été reçue. Un horizon que l'API n'a pas donné est signalé (cellule
    « manquant ») mais n'empêche pas de calculer les autres. `communes` : (code_insee, nom, latitude, longitude)."""
    resultats = []
    for code, nom, latitude, longitude in communes:
        series, manquants = {}, {}
        for horizon in HORIZONS_ORDRE:
            options = {} if attendre is None else {"attendre": attendre}
            try:
                series[horizon] = demander(obtenir_serie, erreur_api, code, modele, horizon,
                                           pause_s=pause_s, afficher=afficher, **options)
            except erreur_api as erreur:
                manquants[horizon] = str(erreur)
        if not series:
            afficher(f"{nom:<12} ECHEC : {manquants['reference']}")
            resultats.append({"code": code, "nom": nom, "echec": manquants["reference"]})
            continue
        reference = (statistiques_reference(bilans_annuels(series["reference"], latitude, "reference"))
                     if "reference" in series else None)
        dims = DimsScript(cultures, [(code, nom, latitude, longitude)],
                          {(code, modele): reference} if reference else {})
        resultat = {"code": code, "nom": nom, "reference": reference, "manquants": manquants, "cultures": {}}
        for culture in cultures:
            resultat["cultures"][culture] = [
                _cellule(series[h], culture, h, modele, dims) if h in series else
                {"horizon": h, "manquant": manquants[h], "verdict": None, "facteur": None, "indicateurs": {}}
                for h in HORIZONS_ORDRE]
        afficher(f"{nom:<12} ok" if not manquants else f"{nom:<12} partiel : pas reçu : " + ", ".join(manquants))
        resultats.append(resultat)
    return resultats


# --- Affichage ----------------------------------------------------------------------------
def _facteur(cellule):
    return "+".join(NOM_COURT[i] for i in cellule["facteur"]) if cellule.get("facteur") else ""


def ligne_matrice(commune, culture, cellules):
    morceaux = []
    for c in cellules:
        if c.get("manquant"):
            morceaux.append(f"{c['horizon']} (pas reçu)")
            continue
        lettre = "?" if c.get("erreur") else LETTRE[c["verdict"]]
        morceaux.append(f"{c['horizon']} {lettre}" + (f"({_facteur(c)})" if _facteur(c) else ""))
    return f"{commune['nom']:<12} {culture:<15} " + "  |  ".join(morceaux)


def lignes_detail(commune, cultures, culture_dims):
    """Le détail d'une commune : une ligne par culture et horizon, avec la valeur de chaque indicateur."""
    texte = []
    ref = commune.get("reference")
    if ref:
        texte.append(f"Référence de l'eau pour {commune['nom']} : bilan moyen {ref['bilan_moyen_mm']:.0f} mm, "
                     f"écart-type {ref['ecart_type_mm']:.0f} mm ({ref['nb_annees']} années)")
    else:
        texte.append(f"Référence de l'eau pour {commune['nom']} : pas reçue, donc pas de verdict pour l'eau")
    for culture in cultures:
        objectif = culture_dims[culture]["gdd_maturite_cj"]
        for c in commune["cultures"][culture]:
            if c.get("manquant"):
                texte.append(f"{culture:<15} {c['horizon']:<9} pas reçu de l'API")
                continue
            if c.get("erreur"):
                texte.append(f"{culture:<15} {c['horizon']:<9} ERREUR : {c['erreur']}")
                continue
            i = c["indicateurs"]
            gdd = i["gdd"].get("valeur")
            part = f" = {100 * gdd / objectif:.1f} % de {objectif:.0f}" if gdd is not None and objectif else ""
            eau = i["bilan_hydrique"]
            texte.append(
                f"{culture:<15} {c['horizon']:<9} "
                f"gel {i['jours_gel'].get('valeur', '?')} j [{LETTRE[i['jours_gel'].get('verdict')]}]  "
                f"gdd {gdd}{part} [{LETTRE[i['gdd'].get('verdict')]}]  "
                f"chaleur {i['stress_thermique'].get('valeur', '?')} j [{LETTRE[i['stress_thermique'].get('verdict')]}]  "
                f"eau {eau.get('valeur', '?')} mm [{LETTRE[eau.get('verdict')]}]  "
                f"=> viabilité {LETTRE[c['verdict']]}" + (f" ({_facteur(c)})" if _facteur(c) else ""))
    return texte


def resume(resultats, cultures):
    """Par culture : combien de combinaisons (commune x horizon) sont non viables, et quel indicateur bloque."""
    texte = ["Résumé : combinaisons non viables (commune x horizon) et indicateur qui bloque"]
    reussies = [r for r in resultats if "echec" not in r]
    for culture in cultures:
        cellules = [c for r in reussies for c in r["cultures"][culture] if not c.get("manquant")]
        non_viables = [c for c in cellules if c["verdict"] == "non_viable"]
        compte = {}
        for c in non_viables:
            for indicateur in c["facteur"] or []:
                compte[NOM_COURT[indicateur]] = compte.get(NOM_COURT[indicateur], 0) + 1
        bloquants = ", ".join(f"{nom} {n} fois" for nom, n in sorted(compte.items(), key=lambda x: -x[1]))
        texte.append(f"  {culture:<15} {len(non_viables):>3} sur {len(cellules)}" + (f"   bloque : {bloquants}" if bloquants else ""))
    echecs = [r["nom"] for r in resultats if "echec" in r]
    if echecs:
        texte.append("Communes non vérifiées (l'API n'a pas répondu) : " + ", ".join(echecs)
                     + " -> relancer la commande plus tard")
    partiels = [f"{r['nom']} ({', '.join(r['manquants'])})" for r in reussies if r.get("manquants")]
    if partiels:
        texte.append("Horizons pas reçus (le reste est calculé) : " + ", ".join(partiels))
    messages = [r["echec"] for r in resultats if "echec" in r] + [m for r in reussies for m in r["manquants"].values()]
    conseil = conseil_limite(messages)
    if conseil:
        texte.append(conseil)
    return "\n".join(texte)


def _sans_accent(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def principal():
    from models.client_api import MODELES, ClientAPIErreur, obtenir_serie

    modele, nom_commune = MODELE_PAR_DEFAUT, None
    for argument in sys.argv[1:]:
        if argument in MODELES:
            modele = argument
        else:
            nom_commune = argument
    communes = lire_communes_du_script()
    cultures = lire_cultures_du_script()
    if nom_commune:
        communes = [c for c in communes if _sans_accent(c[1]) == _sans_accent(nom_commune)]
        if not communes:
            print(f"Commune inconnue : {nom_commune}. Communes disponibles : "
                  + ", ".join(c[1] for c in lire_communes_du_script()))
            return 2
    coordonnees = {code: (lat, lon) for code, _, lat, lon in communes}

    def obtenir(code_insee, nom_modele, horizon):
        return obtenir_serie(code_insee, nom_modele, horizon, lire_coordonnees=coordonnees.get)

    print(f"Modèle {modele}")
    resultats = diagnostiquer(communes, cultures, modele, obtenir, ClientAPIErreur)
    print()
    for r in resultats:
        if "echec" in r:
            continue
        if nom_commune:
            print("\n".join(lignes_detail(r, cultures, cultures)))
        else:
            for culture in cultures:
                print(ligne_matrice(r, culture, r["cultures"][culture]))
            print()
    print(resume(resultats, cultures))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
