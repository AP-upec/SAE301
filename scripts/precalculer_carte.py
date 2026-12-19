"""
Précalcul des résultats pour la carte — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S50, Arthy)

Pourquoi : Fact_Indicateur ne se remplit que quand un visiteur choisit une commune. Sans ce script, la carte
n'affiche que les communes déjà consultées, les autres restent grises. Le script calcule et enregistre les
résultats de TOUTES les communes de Dim_Commune pour les cultures, horizons et modèles demandés.

Il réutilise la chaîne existante (obtenir_serie -> calculer_et_enregistrer) : aucun calcul n'est réécrit ici.
Un second passage avec les mêmes choix REMPLACE les lignes (clé métier), il n'en ajoute pas.

À lancer depuis la racine du projet, avec le .env rempli :
    python -m scripts.precalculer_carte --cultures vigne --horizons reference 2050 --modeles MRI_AGCM3_2_S HiRAM_SIT_HR
    python -m scripts.precalculer_carte --cultures vigne --horizons 2050 --dry-run        # liste sans rien appeler

Attention : chaque (commune, modèle, horizon) fait un appel à Open-Meteo (le cache garde 24 h). 10 communes x
2 horizons x 2 modèles = 40 appels. D'où la pause entre deux appels, l'arrêt automatique si l'API refuse
(erreur 429) et l'option --dry-run. Conseil : commencer par l'horizon 2050 (10 ans), l'horizon reference pèse 3 fois plus.

RGPD : les lignes sont enregistrées avec l'identifiant technique « precalcul-carte », qui ne correspond à
AUCUN visiteur : ce ne sont pas des données personnelles, et la procédure d'effacement d'une session ne les touche pas.
"""
import argparse
import sys
import time

ID_SESSION_PRECALCUL = "precalcul-carte"
HORIZONS = ("reference", "2030", "2040", "2050")
MODELE_PAR_DEFAUT = "MRI_AGCM3_2_S"


def lire_communes_et_cultures():
    from data.acces_base import connecter, DimsBase
    connexion = connecter()
    try:
        communes = [c["code_insee"] for c in DimsBase(connexion).lister_communes_avec_coordonnees()]
        curseur = connexion.cursor()
        curseur.execute("SELECT code_culture FROM Dim_Culture ORDER BY code_culture")
        cultures = [ligne[0] for ligne in curseur.fetchall()]
        curseur.close()
    finally:
        connexion.close()
    return communes, cultures


MAX_ECHECS_API_DE_SUITE = 3      # au-delà : l'API nous limite, on s'arrête au lieu d'insister
ATTENTE_LIMITE_S = 60            # attente avant l'unique nouvelle tentative après un refus de l'API


def precalculer(communes, cultures, horizons, modeles, pause_s=5.0, dry_run=False, sortie=print,
                attente_limite_s=ATTENTE_LIMITE_S, dormir=time.sleep):
    """Renvoie (nb_ok, liste_des_echecs). Un échec n'arrête pas le script : on continue avec la commune suivante."""
    from data.chaine import calculer_et_enregistrer
    from models.client_api import ClientAPIErreur, obtenir_serie

    ok, echecs = 0, []
    total = len(communes) * len(cultures) * len(horizons) * len(modeles)
    numero = 0
    echecs_api_de_suite = 0
    for modele in modeles:
        for horizon in horizons:
            for commune in communes:
                # la série (appel API) ne dépend pas de la culture : un seul appel pour toutes les cultures
                serie = None
                for culture in cultures:
                    numero += 1
                    etiquette = f"[{numero}/{total}] {commune} · {culture} · {horizon} · {modele}"
                    if dry_run:
                        sortie(etiquette + "  (à calculer)")
                        continue
                    try:
                        if serie is None:
                            try:
                                serie = obtenir_serie(commune, modele, horizon)
                            except ClientAPIErreur:
                                sortie(etiquette + f"  API refuse : pause de {attente_limite_s} s puis un nouvel essai")
                                dormir(attente_limite_s)
                                serie = obtenir_serie(commune, modele, horizon)
                            echecs_api_de_suite = 0
                            dormir(pause_s)
                        resultats = calculer_et_enregistrer(serie, culture, horizon, modele, ID_SESSION_PRECALCUL)
                    except ClientAPIErreur as erreur:
                        echecs.append((etiquette, erreur.message))
                        sortie(etiquette + "  ÉCHEC API : " + erreur.message)
                        echecs_api_de_suite += 1
                        if echecs_api_de_suite >= MAX_ECHECS_API_DE_SUITE:
                            sortie("\nL'API refuse plusieurs demandes de suite : ARRÊT. Attendre (une heure, voire "
                                   "le lendemain), puis relancer la même commande : les séries déjà reçues sont en cache.")
                            return ok, echecs
                        break                          # pas de série : inutile d'essayer les autres cultures
                    except Exception as erreur:        # base indisponible, etc.
                        echecs.append((etiquette, f"{type(erreur).__name__}: {erreur}"))
                        sortie(etiquette + f"  ÉCHEC : {type(erreur).__name__}: {erreur}")
                        continue
                    erreurs = {k: v["erreur"] for k, v in resultats.items() if "erreur" in v}
                    if erreurs:
                        echecs.append((etiquette, str(erreurs)))
                        sortie(etiquette + f"  erreurs DATA : {erreurs}")
                    else:
                        ok += 1
                        sortie(etiquette + "  OK")
    return ok, echecs


def main(argv=None):
    parseur = argparse.ArgumentParser(description="Remplit Fact_Indicateur pour toutes les communes (carte).")
    parseur.add_argument("--cultures", nargs="+", help="codes de culture (par défaut : toutes celles de Dim_Culture)")
    parseur.add_argument("--horizons", nargs="+", choices=HORIZONS, default=["reference", "2050"])
    parseur.add_argument("--modeles", nargs="+", default=[MODELE_PAR_DEFAUT])
    parseur.add_argument("--communes", nargs="+", help="codes INSEE (par défaut : toutes celles de Dim_Commune)")
    parseur.add_argument("--pause", type=float, default=5.0, help="secondes entre deux appels à l'API")
    parseur.add_argument("--dry-run", action="store_true", help="affiche ce qui serait calculé, sans appel ni écriture")
    args = parseur.parse_args(argv)

    communes_base, cultures_base = lire_communes_et_cultures()
    communes = args.communes or communes_base
    cultures = args.cultures or cultures_base
    inconnues = [c for c in communes if c not in communes_base] + [c for c in cultures if c not in cultures_base]
    if inconnues:
        print("Inconnu(es) dans la base :", ", ".join(inconnues))
        return 2

    ok, echecs = precalculer(communes, cultures, args.horizons, args.modeles, args.pause, args.dry_run)
    print(f"\n{ok} combinaison(s) enregistrée(s), {len(echecs)} échec(s).")
    for etiquette, raison in echecs:
        print("  -", etiquette, "->", raison)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())