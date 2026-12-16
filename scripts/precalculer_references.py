"""
Précalcule le bilan hydrique de RÉFÉRENCE (1991-2020) de chaque commune et l'enregistre dans
la table Ref_Bilan_Hydrique (pôle DATA).

Pourquoi : le verdict du bilan hydrique compare l'horizon choisi (2030, 2040, 2050) à la référence,
en écarts-types. Recharger 30 ans de météo à chaque demande serait lent et ferait répondre « 429 » à
l'API : on calcule donc la référence une fois, ici, et le calcul la lit dans la base.

Lancer, depuis la racine du projet (fichier .env rempli, migration SQL déjà faite) :
    python -m scripts.precalculer_references
    (arguments facultatifs : un ou plusieurs modèles, MRI_AGCM3_2_S par défaut)
    exemple : python -m scripts.precalculer_references MRI_AGCM3_2_S CMCC_CM2_VHR4

Compte 5 à 15 minutes par modèle (une série de 30 ans par commune). Si l'API répond « 429 » (trop de
demandes), le script attend 70 s et réessaie. Il peut être relancé sans risque : une ligne déjà
enregistrée est simplement remplacée. Il écrit uniquement dans Ref_Bilan_Hydrique.
"""
import sys
import time

from data.calcul_indicateurs import bilans_annuels, statistiques_reference

MODELE_PAR_DEFAUT = "MRI_AGCM3_2_S"


def demander(obtenir_serie, erreur_api, code_insee, modele, horizon, attendre=time.sleep, pause_s=70,
             afficher=print):
    """Demande une série ; si l'API répond « 429 » (trop de demandes), attend puis réessaie (3 essais en tout)."""
    for essai in range(3):
        try:
            return obtenir_serie(code_insee, modele, horizon)
        except erreur_api as erreur:
            if "429" not in str(erreur) or essai == 2:
                raise
            afficher(f"  limite de l'API atteinte : pause de {pause_s} s (essai {essai + 1}/3)...")
            attendre(pause_s)


def precalculer(communes, modele, obtenir_serie, erreur_api, enregistrer, attendre=time.sleep, pause_s=70,
                afficher=print):
    """Calcule et enregistre la référence de chaque commune pour un modèle.

    `communes` : liste de (code_insee, nom, latitude). `enregistrer` : fonction qui reçoit
    code_insee, nom_modele, bilan_moyen_mm, ecart_type_mm, nb_annees (voir models.db).
    Renvoie (nombre de communes enregistrées, liste des noms des communes en échec)."""
    reussies, echecs = 0, []
    for code_insee, nom, latitude in communes:
        try:
            serie = demander(obtenir_serie, erreur_api, code_insee, modele, "reference", attendre, pause_s, afficher)
        except erreur_api as erreur:
            afficher(f"{nom:<12} ÉCHEC : {erreur}")
            echecs.append(nom)
            continue
        statistiques = statistiques_reference(bilans_annuels(serie, float(latitude), "reference"))
        if statistiques is None:
            afficher(f"{nom:<12} ÉCHEC : moins de 2 années exploitables dans la série")
            echecs.append(nom)
            continue
        enregistrer(code_insee=code_insee, nom_modele=modele, **statistiques)
        reussies += 1
        afficher(f"{nom:<12} ok : bilan moyen {statistiques['bilan_moyen_mm']:.0f} mm, "
                 f"écart-type {statistiques['ecart_type_mm']:.0f} mm, {statistiques['nb_annees']} années")
    return reussies, echecs


def principal():
    modeles = sys.argv[1:] or [MODELE_PAR_DEFAUT]

    from data.acces_base import connecter
    from models.client_api import ClientAPIErreur, obtenir_serie
    from models.db import enregistrer_reference_bilan

    connexion = connecter()
    try:
        curseur = connexion.cursor()
        curseur.execute("SELECT code_insee, nom_commune, latitude FROM Dim_Commune ORDER BY nom_commune")
        communes = curseur.fetchall()
        curseur.close()
    finally:
        connexion.close()

    total_echecs = 0
    for modele in modeles:
        print(f"\nModèle {modele}")
        reussies, echecs = precalculer(communes, modele, obtenir_serie, ClientAPIErreur,
                                       enregistrer_reference_bilan)
        print(f"{reussies} commune(s) enregistrée(s) sur {len(communes)}.")
        if echecs:
            print("En échec (relancer le script plus tard) : " + ", ".join(echecs))
            total_echecs += len(echecs)
    return 1 if total_echecs else 0


if __name__ == "__main__":
    sys.exit(principal())
