"""
Preuve qu'un test PEUT échouer — SAÉ 3.01 « Climat & Cultures » (pôle DATA)

Principe (test de mutation) : on copie le module dans un dossier temporaire, on y CASSE VOLONTAIREMENT
une règle du contrat, puis on relance les tests. Si les tests sont bons, ils doivent tomber (code de sortie 1).
Le module d'origine n'est jamais modifié.

Lancer :   python preuve_mutation.py
Résultat : un tableau à l'écran + le fichier preuve_mutation.txt (daté, à joindre au dossier).
Code de sortie : 0 si TOUTES les règles cassées ont été détectées, 1 si une mutation a survécu.
"""
import datetime
import os
import shutil
import subprocess
import sys
import tempfile

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIERS = ["calcul_indicateurs.py", "test_calcul_indicateurs.py", "executeur_tests.py"]

# (description de la règle cassée, texte d'origine dans calcul_indicateurs.py, texte cassé)
MUTATIONS = [
    ("jours_gel : « < seuil » devient « <= seuil »  (journée pile au seuil)",
     'return 1 if t_min < culture["seuil_gel_c"] else 0',
     'return 1 if t_min <= culture["seuil_gel_c"] else 0'),
    ("stress_thermique : « > seuil » devient « >= seuil »  (journée pile au seuil)",
     'return 1 if t_max > culture["seuil_stress_thermique_c"] else 0',
     'return 1 if t_max >= culture["seuil_stress_thermique_c"] else 0'),
    ("gdd : le plafond du maïs n'est plus appliqué",
     "tx = t_max if plafond is None else min(t_max, plafond)",
     "tx = t_max"),
    ("gdd : un jour négatif n'est plus ramené à 0",
     "return max((t_min + tx) / 2 - culture[\"t_base_c\"], 0)",
     "return (t_min + tx) / 2 - culture[\"t_base_c\"]"),
    ("moyenne : on ne divise plus par le nombre d'années",
     "valeur = round(total / nb_annees, 2)",
     "valeur = round(total, 2)"),
    ("nb_annees : on compte aussi les années sans jour valide",
     "    for d, l in dans_fenetre:\n        c = _contribution_jour(",
     "    for d, l in dans_fenetre:\n        annees_valides.add(d.year)\n        c = _contribution_jour("),
    ("fenêtre : elle commence le 2 avril au lieu du 1er",
     "FENETRE = ((4, 1), (10, 31))",
     "FENETRE = ((4, 2), (10, 31))"),
    ("valeurs manquantes : le seuil de 50 % passe à 40 %",
     "SEUIL_DONNEES_MANQUANTES = 0.5",
     "SEUIL_DONNEES_MANQUANTES = 0.4"),
    ("valeur aberrante : t_max < t_min n'est plus ignoré pour le gdd",
     "if t_min is None or t_max is None or t_max < t_min:\n            return None\n        plafond",
     "if t_min is None or t_max is None:\n            return None\n        plafond"),
    ("bilan hydrique : on soustrait la pluie au lieu de l'ajouter",
     "return precip - hargreaves_et0(t_min, t_max, latitude, jour_annee)",
     "return -precip - hargreaves_et0(t_min, t_max, latitude, jour_annee)"),
    ("verdict gel : « viable » exige valeur <= 1 au lieu de == 0",
     'return "viable" if valeur == 0 else ("a_risque" if valeur <= 3 else "non_viable")',
     'return "viable" if valeur <= 1 else ("a_risque" if valeur <= 3 else "non_viable")'),
    ("viabilité : on prend le MEILLEUR verdict au lieu du pire",
     "pire = max(verdicts, key=lambda v: ORDRE_VERDICT[v]) if verdicts else None",
     "pire = min(verdicts, key=lambda v: ORDRE_VERDICT[v]) if verdicts else None"),
    ("résultat : la commune est renvoyée sous le nom id_commune au lieu de code_insee",
     '"code_insee": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,',
     '"id_commune": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,'),
]


def lancer_tests(dossier):
    """Lance les tests dans `dossier` ; renvoie (code de sortie, dernières lignes affichées)."""
    p = subprocess.run([sys.executable, "test_calcul_indicateurs.py"], cwd=dossier,
                       capture_output=True, text=True, timeout=120)
    lignes = [l for l in p.stdout.splitlines() if "ÉCHEC" in l or "ERREUR" in l]
    return p.returncode, lignes


def main():
    horodatage = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    sortie = [f"PREUVE DE MUTATION — {horodatage}",
              "On casse volontairement une règle du module ; les tests doivent échouer (code de sortie 1).", ""]
    survivantes = 0
    with tempfile.TemporaryDirectory() as tmp:
        for f in FICHIERS:
            shutil.copy(os.path.join(DOSSIER, f), os.path.join(tmp, f))
        source = open(os.path.join(tmp, "calcul_indicateurs.py"), encoding="utf-8").read()

        code, _ = lancer_tests(tmp)
        sortie.append(f"Module d'origine (sans rien casser) : code de sortie {code}  ->  "
                      + ("OK, tous les tests passent" if code == 0 else "PROBLÈME : les tests échouent déjà"))
        if code != 0:
            print("\n".join(sortie))
            return 1
        sortie.append("")

        for numero, (nom, ancien, nouveau) in enumerate(MUTATIONS, start=1):
            if source.count(ancien) != 1:
                sortie.append(f"{numero:2d}. {nom}\n    mutation INAPPLICABLE (texte d'origine introuvable ou ambigu)")
                survivantes += 1
                continue
            with open(os.path.join(tmp, "calcul_indicateurs.py"), "w", encoding="utf-8") as f:
                f.write(source.replace(ancien, nouveau))
            code, echecs = lancer_tests(tmp)
            if code == 0:
                survivantes += 1
                sortie.append(f"{numero:2d}. {nom}\n    SURVIVANTE : les tests ne l'ont PAS détectée (code de sortie 0)")
            else:
                sortie.append(f"{numero:2d}. {nom}\n    détectée : code de sortie {code}, {len(echecs)} test(s) en échec")
        with open(os.path.join(tmp, "calcul_indicateurs.py"), "w", encoding="utf-8") as f:
            f.write(source)

    sortie += ["", f"Bilan : {len(MUTATIONS) - survivantes} règle(s) cassée(s) détectée(s) sur {len(MUTATIONS)}."]
    if survivantes:
        sortie.append(f"{survivantes} mutation(s) survivante(s) : il manque un test.")
    texte = "\n".join(sortie)
    print(texte)
    with open(os.path.join(DOSSIER, "preuve_mutation.txt"), "w", encoding="utf-8") as f:
        f.write(texte + "\n")
    return 1 if survivantes else 0


if __name__ == "__main__":
    sys.exit(main())
