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
FICHIERS = ["calcul_indicateurs.py", "test_calcul_indicateurs.py", "executeur_tests.py", "chaine.py", "test_chaine.py"]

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
    # --- Périodes propres à une culture (décision 16) ---
    ("période du blé : la chaleur commence le 2 mai au lieu du 1er",
     '("ble_tendre", "stress_thermique"): ((5, 1), (7, 31)),',
     '("ble_tendre", "stress_thermique"): ((5, 2), (7, 31)),'),
    ("période du blé : la chaleur s'arrête le 1er août au lieu du 31 juillet",
     '("ble_tendre", "stress_thermique"): ((5, 1), (7, 31)),',
     '("ble_tendre", "stress_thermique"): ((5, 1), (8, 1)),'),
    ("période de l'olivier : le gel commence le 2 novembre au lieu du 1er",
     '("olivier", "jours_gel"): ((11, 1), (3, 31)),',
     '("olivier", "jours_gel"): ((11, 2), (3, 31)),'),
    ("période de l'olivier : le gel s'arrête le 1er avril au lieu du 31 mars",
     '("olivier", "jours_gel"): ((11, 1), (3, 31)),',
     '("olivier", "jours_gel"): ((11, 1), (4, 1)),'),
    ("période qui enjambe le 1er janvier : « ou » devient « et » (plus aucun jour gardé)",
     "return mois_jour >= debut or mois_jour <= fin",
     "return mois_jour >= debut and mois_jour <= fin"),
    ("période normale : le premier jour n'est plus compris (« <= » devient « < »)",
     "return debut <= mois_jour <= fin",
     "return debut < mois_jour <= fin"),
    ("période par culture : les exceptions ne sont plus lues (toujours avril-octobre)",
     "return FENETRES_PAR_CULTURE.get((code_culture, indicateur), FENETRE)",
     "return FENETRE"),
    ("période par culture : la période du blé s'applique à toutes les cultures",
     "return FENETRES_PAR_CULTURE.get((code_culture, indicateur), FENETRE)",
     'return FENETRES_PAR_CULTURE.get(("ble_tendre", indicateur), FENETRE)'),
    ("période par culture : le calcul d'un indicateur n'utilise plus la période de la culture",
     "fenetre = fenetre_de(id_culture, indicateur)",
     "fenetre = FENETRE"),
    ("valeurs manquantes : le seuil de 50 % passe à 40 %",
     "SEUIL_DONNEES_MANQUANTES = 0.5",
     "SEUIL_DONNEES_MANQUANTES = 0.4"),
    ("valeur aberrante : t_max < t_min n'est plus ignoré pour le gdd",
     "if t_min is None or t_max is None or t_max < t_min:\n            return None\n        plafond",
     "if t_min is None or t_max is None:\n            return None\n        plafond"),
    ("bilan hydrique : on soustrait la pluie au lieu de l'ajouter",
     "return precip - hargreaves_et0(t_min, t_max, latitude, jour_annee)",
     "return -precip - hargreaves_et0(t_min, t_max, latitude, jour_annee)"),
    ("verdict gel : pile 1 jour par an devient viable (« < 1 » devient « <= 1 »)",
     'return "viable" if valeur < 1 else ("a_risque" if valeur <= 3 else "non_viable")',
     'return "viable" if valeur <= 1 else ("a_risque" if valeur <= 3 else "non_viable")'),
    ("verdict gel : retour à l'ancienne règle (viable seulement à 0 jour)",
     'return "viable" if valeur < 1 else ("a_risque" if valeur <= 3 else "non_viable")',
     'return "viable" if valeur == 0 else ("a_risque" if valeur <= 3 else "non_viable")'),
    ("verdict gel : le seuil « à risque » passe de 3 jours à 2 jours",
     'return "viable" if valeur < 1 else ("a_risque" if valeur <= 3 else "non_viable")',
     'return "viable" if valeur < 1 else ("a_risque" if valeur <= 2 else "non_viable")'),
    ("verdict gel : pile 3 jours par an devient non viable (« <= 3 » devient « < 3 »)",
     'return "viable" if valeur < 1 else ("a_risque" if valeur <= 3 else "non_viable")',
     'return "viable" if valeur < 1 else ("a_risque" if valeur < 3 else "non_viable")'),
    ("viabilité : on prend le MEILLEUR verdict au lieu du pire",
     "pire = max(verdicts, key=lambda v: ORDRE_VERDICT[v]) if verdicts else None",
     "pire = min(verdicts, key=lambda v: ORDRE_VERDICT[v]) if verdicts else None"),
    ("résultat : la commune est renvoyée sous le nom id_commune au lieu de code_insee",
     '"code_insee": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,',
     '"id_commune": code_insee, "id_culture": id_culture, "horizon": horizon, "modele": modele,'),
    # --- Bilan hydrique : verdict en écarts-types (σ) par rapport à la référence 1991-2020 ---
    ("bilan hydrique : le seuil « à risque » passe de 0,75 σ à 1 σ",
     "SEUIL_A_RISQUE_SIGMA = 0.75",
     "SEUIL_A_RISQUE_SIGMA = 1.0"),
    ("bilan hydrique : le seuil « non viable » passe de 1,5 σ à 2 σ",
     "SEUIL_NON_VIABLE_SIGMA = 1.5",
     "SEUIL_NON_VIABLE_SIGMA = 2.0"),
    ("bilan hydrique : pile 0,75 σ devient viable (« < » devient « <= »)",
     "if aggravation < SEUIL_A_RISQUE_SIGMA * sigma:",
     "if aggravation <= SEUIL_A_RISQUE_SIGMA * sigma:"),
    ("bilan hydrique : pile 1,5 σ devient non viable (« <= » devient « < »)",
     'return "a_risque" if aggravation <= SEUIL_NON_VIABLE_SIGMA * sigma else "non_viable"',
     'return "a_risque" if aggravation < SEUIL_NON_VIABLE_SIGMA * sigma else "non_viable"'),
    ("bilan hydrique : l'aggravation est calculée à l'envers (horizon moins référence)",
     'aggravation = ref_bilan["bilan_moyen_mm"] - valeur',
     'aggravation = valeur - ref_bilan["bilan_moyen_mm"]'),
    ("bilan hydrique : à l'horizon « reference », le verdict n'est plus « viable »",
     'if horizon == "reference":\n        return "viable"',
     'if horizon == "reference":\n        return None'),
    ("bilan hydrique : un écart-type nul n'est plus refusé",
     "    if sigma <= 0:\n        return None",
     "    if sigma < 0:\n        return None"),
    ("bilan hydrique : la référence est lue aussi à l'horizon « reference »",
     'if indicateur == "bilan_hydrique" and horizon != "reference":',
     'if indicateur == "bilan_hydrique":'),
    ("bilan hydrique : le verdict oublie la référence",
     '"verdict": _verdict(indicateur, valeur, culture, horizon, ref_bilan),',
     '"verdict": _verdict(indicateur, valeur, culture, horizon),'),
    ("référence : écart-type de population (divisé par n) au lieu d'échantillon (n - 1)",
     "statistics.stdev(valeurs)",
     "statistics.pstdev(valeurs)"),
    ("référence : une seule année donne quand même une statistique",
     "    if len(valeurs) < 2:\n        return None",
     "    if len(valeurs) < 1:\n        return None"),
    ("référence : une année sans jour valide est comptée",
     '        retenus += 1\n        c = _contribution_jour("bilan_hydrique", ligne, None, latitude, jour.timetuple().tm_yday)',
     '        retenus += 1\n        totaux.setdefault(jour.year, 0.0)\n        c = _contribution_jour("bilan_hydrique", ligne, None, latitude, jour.timetuple().tm_yday)'),
    ("référence : la moitié de jours ignorés pile est refusée (« > » devient « >= »)",
     "if retenus == 0 or ignores / retenus > SEUIL_DONNEES_MANQUANTES:",
     "if retenus == 0 or ignores / retenus >= SEUIL_DONNEES_MANQUANTES:"),
    # --- Facteur limitant de la viabilité (décision 12) ---
    ("facteur limitant : la liste est renvoyée dans l'ordre inverse des indicateurs",
     '"facteur_limitant": responsables or None,',
     '"facteur_limitant": responsables[::-1] or None,'),
    ("facteur limitant : seul le premier responsable est gardé",
     '"facteur_limitant": responsables or None,',
     '"facteur_limitant": responsables[:1] or None,'),
    ("facteur limitant : quand tout est viable, les indicateurs viables sont cités",
     'if pire not in (None, "viable") and r["verdict"] == pire]',
     'if r["verdict"] == pire]'),
    ("facteur limitant : un indicateur autre que la viabilité reçoit une liste vide au lieu de null",
     '"facteur_limitant": None,            # seulement renseigné pour la viabilité',
     '"facteur_limitant": [],            # seulement renseigné pour la viabilité'),
]

# (description, texte d'origine dans chaine.py, texte cassé) : la fourchette entre les 2 modèles (décisions 11, 13)
MUTATIONS_CHAINE = [
    ("fourchette : on affiche le verdict le plus favorable au lieu du plus défavorable",
     "verdict = max(connus, key=ORDRE_VERDICT.get)",
     "verdict = min(connus, key=ORDRE_VERDICT.get)"),
    ("fourchette : « accord » vaut toujours vrai",
     '"accord": verdicts[0] == verdicts[1]',
     '"accord": True'),
    ("fourchette : « min » prend la plus grande valeur",
     '"min": None if None in valeurs else min(valeurs),',
     '"min": None if None in valeurs else max(valeurs),'),
    ("fourchette : « max » prend la plus petite valeur",
     '"max": None if None in valeurs else max(valeurs),',
     '"max": None if None in valeurs else min(valeurs),'),
    ("fourchette : un verdict null n'est plus mis de côté",
     "connus = [v for v in verdicts if v is not None]",
     "connus = verdicts"),
    ("fourchette : le facteur limitant ne regarde que le premier modèle",
     'for r in resultats if r["verdict"] == verdict for i in (r["facteur_limitant"] or [])}',
     'for r in resultats[:1] if r["verdict"] == verdict for i in (r["facteur_limitant"] or [])}'),
    ("fourchette : le facteur limitant cite aussi les responsables d'un modèle moins défavorable",
     'for r in resultats if r["verdict"] == verdict for i in (r["facteur_limitant"] or [])}',
     'for r in resultats for i in (r["facteur_limitant"] or [])}'),
    ("fourchette : le facteur limitant est trié par ordre alphabétique au lieu de l'ordre des indicateurs",
     "facteur = [i for i in INDICATEURS_DE_BASE if i in responsables] or None",
     "facteur = sorted(responsables) or None"),
    ("fourchette : des modèles en trop dans series_par_modele sont acceptés",
     "set(series_par_modele) != set(MODELES_RETENUS)",
     "not set(MODELES_RETENUS) <= set(series_par_modele)"),
    ("fourchette : deux séries de communes différentes sont acceptées",
     "if len(communes) > 1:",
     "if len(communes) > 2:"),
    ("fourchette : le message d'erreur ne dit plus quel modèle est en cause",
     "f\"Modèle {modele} : {r['message']}\"",
     "f\"{r['message']}\""),
    ("fourchette : seul le premier modèle est enregistré",
     "for modele in MODELES_RETENUS:\n            _enregistrer_resultat(enregistrer, par_modele[modele])",
     "for modele in MODELES_RETENUS[:1]:\n            _enregistrer_resultat(enregistrer, par_modele[modele])"),
]


def lancer_tests(dossier, script="test_calcul_indicateurs.py"):
    """Lance le fichier de tests `script` dans `dossier` ; renvoie (code de sortie, lignes en échec)."""
    p = subprocess.run([sys.executable, script], cwd=dossier,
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
        groupes = [("calcul_indicateurs.py", "test_calcul_indicateurs.py", MUTATIONS),
                   ("chaine.py", "test_chaine.py", MUTATIONS_CHAINE)]
        for _, script, _ in groupes:
            code, _ = lancer_tests(tmp, script)
            sortie.append(f"Module d'origine (sans rien casser), {script} : code de sortie {code}  ->  "
                          + ("OK, tous les tests passent" if code == 0 else "PROBLÈME : les tests échouent déjà"))
            if code != 0:
                print("\n".join(sortie))
                return 1
        sortie.append("")

        numero = 0
        for fichier, script, mutations in groupes:
            source = open(os.path.join(tmp, fichier), encoding="utf-8").read()
            for nom, ancien, nouveau in mutations:
                numero += 1
                if source.count(ancien) != 1:
                    sortie.append(f"{numero:2d}. {nom}\n    mutation INAPPLICABLE (texte d'origine introuvable ou ambigu)")
                    survivantes += 1
                    continue
                with open(os.path.join(tmp, fichier), "w", encoding="utf-8") as f:
                    f.write(source.replace(ancien, nouveau))
                code, echecs = lancer_tests(tmp, script)
                if code == 0:
                    survivantes += 1
                    sortie.append(f"{numero:2d}. {nom}\n    SURVIVANTE : les tests ne l'ont PAS détectée (code de sortie 0)")
                else:
                    sortie.append(f"{numero:2d}. {nom}\n    détectée : code de sortie {code}, {len(echecs)} test(s) en échec")
            with open(os.path.join(tmp, fichier), "w", encoding="utf-8") as f:
                f.write(source)

    total = len(MUTATIONS) + len(MUTATIONS_CHAINE)
    sortie += ["", f"Bilan : {total - survivantes} règle(s) cassée(s) détectée(s) sur {total}."]
    if survivantes:
        sortie.append(f"{survivantes} mutation(s) survivante(s) : il manque un test.")
    texte = "\n".join(sortie)
    print(texte)
    with open(os.path.join(DOSSIER, "preuve_mutation.txt"), "w", encoding="utf-8") as f:
        f.write(texte + "\n")
    return 1 if survivantes else 0


if __name__ == "__main__":
    sys.exit(main())
