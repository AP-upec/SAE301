"""
Vérifie que les 2 modèles climatiques du contrat (décision 11) donnent bien des données pour les
10 communes et les 4 horizons (pôle DATA). N'écrit rien en base et ne s'y connecte pas : les communes
sont lues dans sql/Script_v3.sql.

Lancer, depuis la racine du projet :
    python -m scripts.verifier_modeles
    (arguments facultatifs : un ou plusieurs modèles ; par défaut MRI_AGCM3_2_S et CMCC_CM2_VHR4)

Pour chaque commune, modèle et horizon : une ligne avec le nombre de jours reçus (et attendus), la part de
jours inutilisables dans la fenêtre du 1er avril au 31 octobre (au moins une valeur t_min, t_max ou precip
manquante), et un verdict :
    OK          données complètes ;
    A VERIFIER  des jours manquent, ou plus de 50 % des jours de la fenêtre sont inutilisables ;
    ECHEC       l'API n'a pas répondu (après 3 essais).

Les séries sont gardées dans le cache (24 h, 20 Mo au maximum : environ un modèle pour les 10 communes ; les plus
anciennes sont supprimées en premier). Compte une demi-heure à une heure pour les 2 modèles : l'API refuse souvent
les demandes et le script attend 70 s à chaque refus.
"""
import re
import sys
import time
from datetime import date
from pathlib import Path

from models.client_api import HORIZONS
from scripts.precalculer_references import conseil_limite, demander

MODELES_DU_CONTRAT = ["MRI_AGCM3_2_S", "CMCC_CM2_VHR4"]
MOIS_FENETRE = range(4, 11)          # 1er avril -> 31 octobre (contrat, partie C)
SEUIL_INUTILISABLE_PCT = 50.0        # règle des 50 % du contrat (DONNEES_INSUFFISANTES)
CHEMIN_SCRIPT_SQL = Path(__file__).resolve().parent.parent / "sql" / "Script_v3.sql"


def lire_communes_du_script(chemin=CHEMIN_SCRIPT_SQL):
    """Lit les communes de l'INSERT de Dim_Commune : liste de (code_insee, nom, latitude, longitude)."""
    texte = Path(chemin).read_text(encoding="utf-8")
    debut = texte.index("INSERT INTO Dim_Commune")
    bloc = texte[debut:texte.index(";", debut)]
    motif = r"\(\s*'([0-9AB]{5})'\s*,\s*'([^']+)'\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)"
    return [(code, nom, float(lat), float(lon)) for code, nom, lat, lon in re.findall(motif, bloc)]


def verifier_serie(serie, horizon):
    """Contrôle une série reçue. Renvoie un dictionnaire : nb_jours, nb_attendus, pct_inutilisables, statut, raison."""
    debut, fin = HORIZONS[horizon]
    attendus = (date.fromisoformat(fin) - date.fromisoformat(debut)).days + 1
    fenetre = [ligne for ligne in serie if int(ligne["date"][5:7]) in MOIS_FENETRE]
    inutilisables = [ligne for ligne in fenetre
                     if ligne["t_min"] is None or ligne["t_max"] is None or ligne["precip"] is None]
    pct = 100.0 * len(inutilisables) / len(fenetre) if fenetre else 100.0

    raisons = []
    if not serie:
        raisons.append("série vide")
    elif len(serie) < attendus:
        raisons.append(f"{attendus - len(serie)} jour(s) manquant(s)")
    if serie and not fenetre:
        raisons.append("aucun jour dans la fenêtre avril-octobre")
    elif pct > SEUIL_INUTILISABLE_PCT:
        raisons.append(f"plus de {SEUIL_INUTILISABLE_PCT:.0f} % de jours inutilisables dans la fenêtre")
    return {"nb_jours": len(serie), "nb_attendus": attendus, "pct_inutilisables": round(pct, 1),
            "statut": "A VERIFIER" if raisons else "OK", "raison": ", ".join(raisons)}


def verifier(communes, modeles, obtenir_serie, erreur_api, attendre=time.sleep, pause_s=70, afficher=print):
    """Demande chaque (commune, modèle, horizon) et renvoie la liste des lignes de résultat.

    `communes` : liste de (code_insee, nom, latitude, longitude). Une commune en échec n'arrête pas les autres."""
    lignes = []
    for modele in modeles:
        afficher(f"\nModèle {modele}")
        for code_insee, nom, *_ in communes:
            for horizon in HORIZONS:
                try:
                    serie = demander(obtenir_serie, erreur_api, code_insee, modele, horizon, attendre, pause_s, afficher)
                except erreur_api as erreur:
                    ligne = {"nom": nom, "modele": modele, "horizon": horizon, "statut": "ECHEC",
                             "raison": str(erreur), "nb_jours": 0, "nb_attendus": 0, "pct_inutilisables": None}
                else:
                    ligne = {"nom": nom, "modele": modele, "horizon": horizon, **verifier_serie(serie, horizon)}
                lignes.append(ligne)
                afficher(_texte(ligne))
    return lignes


def _texte(ligne):
    if ligne["statut"] == "ECHEC":
        return f"{ligne['nom']:<12} {ligne['horizon']:<10} ECHEC : {ligne['raison']}"
    suite = f" ({ligne['raison']})" if ligne["raison"] else ""
    return (f"{ligne['nom']:<12} {ligne['horizon']:<10} {ligne['nb_jours']:>6} jours sur {ligne['nb_attendus']:<6} "
            f"inutilisables dans la fenêtre : {ligne['pct_inutilisables']:>5.1f} %  {ligne['statut']}{suite}")


def resume(lignes, modeles):
    """Texte final : pour chaque modèle, le nombre de lignes OK et la liste de celles à regarder."""
    texte = ["\nRésumé"]
    for modele in modeles:
        des_modeles = [ligne for ligne in lignes if ligne["modele"] == modele]
        problemes = [ligne for ligne in des_modeles if ligne["statut"] != "OK"]
        texte.append(f"{modele} : {len(des_modeles) - len(problemes)} OK sur {len(des_modeles)}")
        for ligne in problemes:
            texte.append(f"    {ligne['statut']} - {ligne['nom']}, horizon {ligne['horizon']} : {ligne['raison']}")
    echecs = [ligne["raison"] for ligne in lignes if ligne["statut"] == "ECHEC"]
    if echecs:
        texte.append("\nECHEC = série non reçue, donc non vérifiée (ce n'est pas un problème de données ; "
                     "A VERIFIER, lui, est un problème de données).")
        conseil = conseil_limite(echecs)
        if conseil:
            texte.append(conseil)
    return "\n".join(texte)


def principal():
    modeles = sys.argv[1:] or MODELES_DU_CONTRAT
    communes = lire_communes_du_script()
    coordonnees = {code: (lat, lon) for code, _, lat, lon in communes}

    from models.client_api import ClientAPIErreur, obtenir_serie

    def obtenir(code_insee, modele, horizon):
        return obtenir_serie(code_insee, modele, horizon, lire_coordonnees=coordonnees.get)

    lignes = verifier(communes, modeles, obtenir, ClientAPIErreur)
    print(resume(lignes, modeles))
    return 0 if all(ligne["statut"] == "OK" for ligne in lignes) else 1


if __name__ == "__main__":
    sys.exit(principal())
