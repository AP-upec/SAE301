"""
Page « Et en 2050 ? » : le décalage des zones de culture — SAÉ 3.01 « Climat & Cultures » (pôle DATA, S51)

C'est l'effet « waouh » DATA : pour chaque culture, une carte de France avec le verdict de chaque commune
en 1991-2020 (à gauche) et en 2050 (à droite), puis un tableau qui résume tout.

Ce script ne calcule rien : il LIT les résultats déjà enregistrés par le précalcul (session « precalcul-carte »),
avec les fonctions de data/donnees_carte.py, et écrit UNE page HTML autonome (sans internet, sans JavaScript).

Utilisation (depuis la racine du projet, avec le .env) :
    python -m scripts.carte_decalage                   # écrit docs/decalage-2050.html
    python -m scripts.carte_decalage --sortie autre.html
    python -m scripts.carte_decalage --modele MRI_AGCM3_2_S    # un seul modèle

Règles (à expliquer à l'oral) :
  - le verdict d'une commune est le PIRE de ses 2 modèles (principe de précaution) ;
  - une commune sans résultat est grise, on ne devine jamais un verdict ;
  - « se dégrade » = le verdict est pire en 2050 qu'en 1991-2020 ; « s'améliore » = meilleur ; « stable » = identique ;
  - le contour de la France est simplifié (Corse non représentée) ; la position des communes est exacte.
"""
import argparse
import html
import math
import os
import sys
from datetime import date

CULTURES = ("vigne", "olivier", "ble_tendre", "mais_grain", "tournesol", "pomme_de_terre")

# (symbole, couleur, texte) : la couleur ne porte jamais seule l'information, le symbole et le texte la répètent
STYLE_VERDICT = {
    "viable": ("✓", "#2e7d32", "viable"),
    "a_risque": ("!", "#e08a00", "à risque"),
    "non_viable": ("✕", "#c62828", "non viable"),
    None: ("?", "#8d8d8d", "non calculé"),
}

# Contour simplifié de la France métropolitaine, (longitude, latitude), dans le sens des aiguilles d'une montre
CONTOUR = [
    (2.55, 51.09), (3.10, 50.78), (3.60, 50.40), (4.15, 50.25), (4.85, 50.15), (5.45, 49.52), (5.80, 49.50),
    (6.37, 49.46), (7.05, 49.15), (8.23, 48.97), (7.78, 48.58), (7.58, 47.58), (7.00, 47.50), (6.35, 46.90),
    (6.37, 46.70), (6.10, 46.15), (6.87, 45.92), (7.05, 45.65), (6.65, 45.20), (6.72, 44.93), (6.90, 44.40),
    (7.60, 44.15), (7.53, 43.78), (7.10, 43.60), (6.75, 43.40), (6.15, 43.08), (5.35, 43.20), (4.85, 43.40),
    (4.43, 43.45), (3.70, 43.40), (3.15, 43.15), (3.04, 42.78), (3.17, 42.45), (1.95, 42.43), (1.45, 42.60),
    (0.70, 42.80), (-0.05, 42.70), (-0.75, 42.95), (-1.35, 43.05), (-1.78, 43.37), (-1.55, 43.50), (-1.30, 44.20),
    (-1.25, 44.65), (-1.07, 45.55), (-1.15, 46.15), (-1.80, 46.50), (-2.20, 47.20), (-3.10, 47.50), (-3.37, 47.75),
    (-4.10, 47.85), (-4.73, 48.04), (-4.78, 48.40), (-4.55, 48.65), (-3.95, 48.73), (-3.30, 48.85), (-2.75, 48.60),
    (-2.00, 48.65), (-1.50, 48.65), (-1.60, 48.84), (-1.60, 49.30), (-1.62, 49.65), (-1.95, 49.70), (-1.26, 49.68),
    (-1.10, 49.40), (-0.30, 49.35), (0.10, 49.50), (0.37, 49.76), (1.08, 49.93), (1.55, 50.20), (1.60, 50.72),
    (1.85, 50.95),
]

LON_MIN, LAT_MAX, ECHELLE, MARGE = -5.2, 51.3, 21.0, 8.0
NOM_SOUS_LE_ROND = {"31555"}     # Toulouse : sinon son nom passe sous le rond de Montpellier
COS_LAT = math.cos(math.radians(46.5))
LARGEUR_SVG = round((8.6 - LON_MIN) * COS_LAT * ECHELLE + 2 * MARGE)
HAUTEUR_SVG = round((LAT_MAX - 42.0) * ECHELLE + 2 * MARGE)


def _xy(longitude, latitude):
    """Longitude, latitude -> position dans le dessin (projection simple, suffisante pour la France)."""
    return (round((float(longitude) - LON_MIN) * COS_LAT * ECHELLE + MARGE, 1),
            round((LAT_MAX - float(latitude)) * ECHELLE + MARGE, 1))


def _e(texte):
    return html.escape("" if texte is None else str(texte), quote=True)


def _carte_svg(points, cle_verdict, titre, bascules=False):
    """Une carte : le contour, puis un rond par commune (couleur + symbole + nom)."""
    contour = " ".join(f"{x},{y}" for x, y in (_xy(lo, la) for lo, la in CONTOUR))
    morceaux = [f'<svg viewBox="0 0 {LARGEUR_SVG} {HAUTEUR_SVG}" role="img" aria-label="{_e(titre)}" class="carte">',
                f'<polygon points="{contour}" class="contour"/>']
    for p in sorted(points, key=lambda q: q["code_insee"]):
        verdict = p.get(cle_verdict)
        symbole, couleur, texte = STYLE_VERDICT.get(verdict, STYLE_VERDICT[None])
        x, y = _xy(p["longitude"], p["latitude"])
        anneau = ' stroke="#111" stroke-width="2.6"' if bascules and p.get("bascule") else ' stroke="#fff" stroke-width="1.2"'
        cote_gauche = float(p["longitude"]) > 4.5     # les communes de l'Est : nom à gauche du rond, pour ne pas sortir
        dx, dy, ancre = (-10, 3, "end") if cote_gauche else (10, 3, "start")
        if p["code_insee"] in NOM_SOUS_LE_ROND:
            dx, dy, ancre = 0, 20, "middle"
        morceaux.append(
            f'<g><title>{_e(p["nom_commune"])} : {texte}</title>'
            f'<circle cx="{x}" cy="{y}" r="8" fill="{couleur}"{anneau}/>'
            f'<text x="{x}" y="{y + 3.2}" class="symbole" text-anchor="middle">{symbole}</text>'
            f'<text x="{x + dx}" y="{y + dy}" class="nom" text-anchor="{ancre}">{_e(p["nom_commune"])}</text></g>')
    morceaux.append("</svg>")
    return "".join(morceaux)


def _noms(points, evolution):
    return [p["nom_commune"] for p in sorted(points, key=lambda q: -float(q["latitude"])) if p.get("evolution") == evolution]


def _phrase(liste):
    return ", ".join(_e(n) for n in liste) if liste else "aucune"


def _section_culture(code, points, horizon_avant, horizon_apres):
    nom = next((p.get("nom_culture") for p in points if p.get("nom_culture")), code)
    degrade, stable, ameliore = _noms(points, "degrade"), _noms(points, "stable"), _noms(points, "ameliore")
    incomplets = [p["nom_commune"] for p in points if p.get("evolution") is None]
    non_comparables = [p["nom_commune"] for p in points if p.get("evolution") is not None and not p.get("modeles_comparables")]
    lignes = [f'<section class="culture"><h2>{_e(nom)}</h2>',
              f'<p class="resume"><b class="degrade">Se dégrade ({len(degrade)})</b> : {_phrase(degrade)}'
              f' · <b>Stable ({len(stable)})</b> : {_phrase(stable)}'
              f' · <b class="ameliore">S\'améliore ({len(ameliore)})</b> : {_phrase(ameliore)}</p>']
    if incomplets:
        lignes.append(f'<p class="alerte">Non comparable (résultat manquant) : {_phrase(incomplets)}.</p>')
    if non_comparables:
        lignes.append(f'<p class="alerte">Attention : pas les mêmes modèles avant et après pour {_phrase(non_comparables)}.</p>')
    lignes.append('<div class="paire">'
                  f'<figure><figcaption>{_e(_libelle(horizon_avant))}</figcaption>'
                  f'{_carte_svg(points, "verdict_avant", f"{nom} : verdicts en {_libelle(horizon_avant)}")}</figure>'
                  f'<figure><figcaption>{_e(_libelle(horizon_apres))} <small>(trait noir : le verdict se dégrade)</small></figcaption>'
                  f'{_carte_svg(points, "verdict_apres", f"{nom} : verdicts en {_libelle(horizon_apres)}", bascules=True)}</figure>'
                  '</div></section>')
    return "".join(lignes)


def _libelle(horizon):
    return {"reference": "1991-2020", "2030": "2021-2030", "2040": "2031-2040", "2050": "2041-2050"}.get(horizon, horizon)


def _cellule(point):
    if point is None:
        return '<td class="vide">—</td>'
    sa, _, ta = STYLE_VERDICT.get(point.get("verdict_avant"), STYLE_VERDICT[None])
    sb, cb, tb = STYLE_VERDICT.get(point.get("verdict_apres"), STYLE_VERDICT[None])
    fleche = " ⬊" if point.get("bascule") else ""
    return (f'<td style="background:{cb}22;border-left:5px solid {cb}" title="{_e(ta)} puis {_e(tb)}">'
            f'<span class="sym">{sa}</span> → <span class="sym">{sb}</span> {_e(tb)}{fleche}</td>')


def _tableau(resultats, horizon_avant, horizon_apres):
    """Communes du nord au sud, cultures en colonnes : « avant → après »."""
    par_culture = {code: {p["code_insee"]: p for p in pts} for code, pts in resultats.items()}
    communes = {}
    for pts in resultats.values():
        for p in pts:
            communes[p["code_insee"]] = p
    ordre = sorted(communes.values(), key=lambda p: -float(p["latitude"]))
    noms_cultures = {code: next((p.get("nom_culture") for p in pts if p.get("nom_culture")), code)
                     for code, pts in resultats.items()}
    entete = "".join(f"<th>{_e(noms_cultures[c])}</th>" for c in resultats)
    lignes = []
    for commune in ordre:
        cases = "".join(_cellule(par_culture[c].get(commune["code_insee"])) for c in resultats)
        lignes.append(f'<tr><th scope="row">{_e(commune["nom_commune"])}</th>{cases}</tr>')
    return (f'<h2>Tout en un tableau</h2><p>Communes du nord au sud. Chaque case : verdict en {_e(_libelle(horizon_avant))}'
            f' → verdict en {_e(_libelle(horizon_apres))}. ⬊ = le verdict se dégrade.</p>'
            f'<div class="defile"><table><thead><tr><th>Commune</th>{entete}</tr></thead>'
            f'<tbody>{"".join(lignes)}</tbody></table></div>')


CSS = """
body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;margin:0;background:#fbf7ea;color:#1d2b1d;line-height:1.45}
main{max-width:1080px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:1.7rem;color:#1b5e20;margin:.2em 0}h2{color:#1b5e20;margin:1.2em 0 .3em;font-size:1.3rem}
.intro{background:#fff;border-radius:12px;padding:12px 16px;border:1px solid #d7e3d0}
.legende{display:flex;flex-wrap:wrap;gap:14px;margin:10px 0}.legende span{display:inline-flex;align-items:center;gap:6px}
.pastille{display:inline-block;width:22px;height:22px;border-radius:50%;color:#fff;text-align:center;font-weight:700;line-height:22px}
section.culture{background:#fff;border-radius:12px;padding:6px 16px 16px;margin:16px 0;border:1px solid #d7e3d0}
.resume{margin:.2em 0 .6em}.degrade{color:#c62828}.ameliore{color:#2e7d32}.alerte{color:#8a4b00;margin:.2em 0}
.paire{display:flex;flex-wrap:wrap;gap:16px;justify-content:center}figure{margin:0;text-align:center}
figcaption{font-weight:600;margin-bottom:4px}figcaption small{font-weight:400}
svg.carte{width:min(100%,380px);height:auto}.contour{fill:#eef3e6;stroke:#9db08f;stroke-width:1.2}
.symbole{font-size:10px;fill:#fff;font-weight:700}.nom{font-size:8.5px;fill:#1d2b1d;paint-order:stroke;stroke:#fff;stroke-width:2.2px}
.defile{overflow-x:auto}table{border-collapse:collapse;width:100%;background:#fff;font-size:.92rem}
th,td{border:1px solid #d7e3d0;padding:6px 8px;text-align:left}thead th{background:#e6efdd}.vide{color:#999}
.sym{font-weight:700}.note{font-size:.9rem;color:#4a574a;margin-top:18px}
"""


def construire_page(resultats, horizon_avant="reference", horizon_apres="2050", nom_modele=None, jour=None):
    """resultats : {code_culture: liste de points de comparer_points}. Renvoie le texte HTML complet."""
    jour = jour or date.today().strftime("%d/%m/%Y")
    prudent = (f"celui du modèle {_e(nom_modele)}" if nom_modele
               else "le plus prudent des 2 modèles retenus (MRI_AGCM3_2_S et CMCC_CM2_VHR4)")
    legende = "".join(
        f'<span><i class="pastille" style="background:{c}">{s}</i> {t}</span>' for s, c, t in
        (STYLE_VERDICT["viable"], STYLE_VERDICT["a_risque"], STYLE_VERDICT["non_viable"], STYLE_VERDICT[None]))
    sections = "".join(_section_culture(code, pts, horizon_avant, horizon_apres) for code, pts in resultats.items())
    return (f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Climature : et en {_e(_libelle(horizon_apres))} ?</title><style>{CSS}</style></head><body><main>'
            f'<h1>Climature : que deviennent nos cultures d\'ici 2050 ?</h1>'
            f'<div class="intro"><p>Pour chaque culture, la carte de gauche montre le verdict de viabilité de dix communes'
            f' sur la période {_e(_libelle(horizon_avant))}, celle de droite sur {_e(_libelle(horizon_apres))}.'
            f' Le verdict d\'une commune est {prudent}.'
            f' Les calculs viennent de la météo d\'Open-Meteo ; une projection n\'est pas une prédiction.</p>'
            f'<div class="legende">{legende}</div></div>'
            f'{sections}{_tableau(resultats, horizon_avant, horizon_apres)}'
            f'<p class="note">Page produite le {_e(jour)} par scripts/carte_decalage.py à partir des résultats précalculés. '
            f'Contour de la France simplifié (Corse non représentée) ; la position des communes est exacte. '
            f'Les seuils de verdict sont des choix d\'équipe (voir docs/CONTRAT-INTERFACE.md, décisions 10, 15 et 16) '
            f'et un horizon est une moyenne sur 10 ans : le verdict peut donc varier d\'une période à l\'autre.</p>'
            f'</main></body></html>')


def lire_resultats(dims, cultures, horizon_avant, horizon_apres, nom_modele=None):
    """Lit en base, pour chaque culture, la comparaison avant/après (une ligne de data/donnees_carte.py)."""
    from data.donnees_carte import preparer_carte_avant_apres
    return {code: preparer_carte_avant_apres(dims, code, horizon_avant, horizon_apres, nom_modele) for code in cultures}


def main(argv=None):
    analyseur = argparse.ArgumentParser(description="Écrit la page « décalage des zones de culture d'ici 2050 ».")
    analyseur.add_argument("--sortie", default=os.path.join("docs", "decalage-2050.html"))
    analyseur.add_argument("--modele", default=None, help="un seul modèle (par défaut : les deux)")
    analyseur.add_argument("--avant", default="reference", choices=("reference", "2030", "2040", "2050"))
    analyseur.add_argument("--apres", default="2050", choices=("reference", "2030", "2040", "2050"))
    args = analyseur.parse_args(argv)

    from data.acces_base import connecter, DimsBase
    connexion = connecter()
    try:
        resultats = lire_resultats(DimsBase(connexion), CULTURES, args.avant, args.apres, args.modele)
    finally:
        connexion.close()

    calcules = sum(1 for pts in resultats.values() for p in pts if p.get("evolution") is not None)
    total = sum(len(pts) for pts in resultats.values())
    with open(args.sortie, "w", encoding="utf-8") as fichier:
        fichier.write(construire_page(resultats, args.avant, args.apres, args.modele))
    print(f"Page écrite : {args.sortie}")
    print(f"{calcules} comparaison(s) complète(s) sur {total} (communes × cultures).")
    if calcules < total:
        print("Il manque des résultats : relancer le précalcul (python -m scripts.precalculer_carte) puis ce script.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
