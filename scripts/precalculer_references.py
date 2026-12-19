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
import re
import sys
import time

from data.calcul_indicateurs import bilans_annuels, statistiques_reference

MODELE_PAR_DEFAUT = "MRI_AGCM3_2_S"
LIMITE_LONGUE_S = 300        # au-delà, attendre 70 s ne sert à rien : la limite de l'heure ou du jour est atteinte


def secondes_avant_nouvel_essai(erreur):
    """Lit « Retry-After NNN s » dans le message d'une erreur 429. Renvoie None s'il n'y est pas."""
    trouve = re.search(r"Retry-After (\d+)", str(erreur))
    return int(trouve.group(1)) if trouve else None


def conseil_limite(textes):
    """Phrase à afficher si une des erreurs est une limite LONGUE (celle de l'heure ou du jour), sinon None.
    L'API Open-Meteo compte la longueur des séries : une série de 30 ans pèse beaucoup plus qu'une de 10 ans."""
    attentes = [s for s in (secondes_avant_nouvel_essai(t) for t in textes) if s and s > LIMITE_LONGUE_S]
    if not attentes:
        return None
    s = max(attentes)
    return (f"L'API a atteint sa limite de demandes (nouvel essai possible dans environ {s // 3600} h "
            f"{s % 3600 // 60:02d} min). Relance plus tard, ou depuis un autre réseau (partage de connexion du téléphone) : "
            "la limite est comptée par connexion.")


def demander(obtenir_serie, erreur_api, code_insee, modele, horizon, attendre=time.sleep, pause_s=70,
             afficher=print):
    """Demande une série ; si l'API répond « 429 » (trop de demandes), attend puis réessaie (3 essais en tout)."""
    for essai in range(3):
        try:
            return obtenir_serie(code_insee, modele, horizon)
        except erreur_api as erreur:
            attente = secondes_avant_nouvel_essai(erreur)
            if "429" not in str(erreur) or essai == 2 or (attente and attente > LIMITE_LONGUE_S):
                raise                      # autre erreur, dernier essai, ou limite trop longue pour attendre
            afficher(f"  limite de l'API atteinte : pause de {pause_s} s (essai {essai + 1}/3)...")
            attendre(pause_s)


def precalculer(communes, modele, obtenir_serie, erreur_api, enregistrer, attendre=time.sleep, pause_s=70,
                afficher=print):
    """Calcule et enregistre la référence de chaque commune pour un modèle.

    `communes` : liste de (code_insee, nom, latitude). `enregistrer` : fonction qui reçoit
    code_insee, nom_modele, bilan_moyen_mm, ecart_type_mm, nb_annees (voir models.db).
    Renvoie (nombre de communes enregistrées, liste des noms des communes en échec)."""
    reussies, echecs, conseil_donne = 0, [], False
    for code_insee, nom, latitude in communes:
        try:
            serie = demander(obtenir_serie, erreur_api, code_insee, modele, "reference", attendre, pause_s, afficher)
        except erreur_api as erreur:
            afficher(f"{nom:<12} ÉCHEC : {erreur}")
            echecs.append(nom)
            conseil = None if conseil_donne else conseil_limite([str(erreur)])
            if conseil:
                afficher(conseil)
                conseil_donne = True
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
