"""Dessin de la carte de France de la page « Et en 2050 ? » (pôle DEV).

On réutilise le contour et la projection de DATA (scripts/carte_decalage.py, Jade) pour que la carte du site
soit exactement la même que leur page ; ici, on prépare seulement les positions, le dessin est dans
templates/en_2050.html (SVG, sans JavaScript, couleurs dans design.css)."""
from scripts.carte_decalage import CONTOUR, HAUTEUR_SVG, LARGEUR_SVG, NOM_SOUS_LE_ROND, _xy

LONGITUDE_EST = 4.5     # à l'est de cette longitude, le nom s'écrit à gauche du rond pour ne pas sortir de la carte


def dessiner_carte(points, cle_verdict):
    """points : un dict par commune (data/donnees_carte.py) ; cle_verdict : "verdict_avant" ou "verdict_apres".
    Renvoie {"largeur", "hauteur", "contour", "communes": [{x, y, verdict, nom, nom_x, nom_y, ancre, degrade}]}."""
    communes = []
    for p in sorted(points, key=lambda q: q["code_insee"]):
        x, y = _xy(p["longitude"], p["latitude"])
        if p["code_insee"] in NOM_SOUS_LE_ROND:
            nom_x, nom_y, ancre = x, y + 20, "middle"
        elif float(p["longitude"]) > LONGITUDE_EST:
            nom_x, nom_y, ancre = x - 11, y + 3, "end"
        else:
            nom_x, nom_y, ancre = x + 11, y + 3, "start"
        communes.append({
            "x": x, "y": y, "verdict": p.get(cle_verdict) or "aucun", "nom": p["nom_commune"],
            "nom_x": round(nom_x, 1), "nom_y": round(nom_y, 1), "ancre": ancre,
            "degrade": cle_verdict == "verdict_apres" and p.get("evolution") == "degrade",
        })
    contour = " ".join(f"{x},{y}" for x, y in (_xy(lon, lat) for lon, lat in CONTOUR))
    return {"largeur": LARGEUR_SVG, "hauteur": HAUTEUR_SVG, "contour": contour, "communes": communes}


def regrouper_evolutions(points):
    """Noms des communes du nord au sud, par évolution : {"degrade": [...], "stable": [...], "ameliore": [...],
    "incomplet": [...]} (incomplet = un des deux verdicts manque : on ne devine rien)."""
    groupes = {"degrade": [], "stable": [], "ameliore": [], "incomplet": []}
    for p in sorted(points, key=lambda q: -float(q["latitude"])):
        groupes[p.get("evolution") or "incomplet"].append(p["nom_commune"])
    return groupes
