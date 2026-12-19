"""Dessin des courbes d'évolution (E3) : transforme une courbe de DATA (data/courbes.py) en coordonnées SVG.
Pour chaque indicateur :
  - l'axe horizontal = les 4 horizons (1991-2020, 2030, 2040, 2050) ;
  - la BANDE colorée = la fourchette entre les 2 modèles (de min à max) : c'est l'incertitude ;
  - une ligne fine par modèle ;
  - un point par horizon, coloré selon le verdict (le plus défavorable des 2 modèles).
"""

LARGEUR, HAUTEUR = 560, 220
MARGE_GAUCHE, MARGE_DROITE, MARGE_HAUT, MARGE_BAS = 64, 24, 16, 36
HORIZONS_AXE = ["reference", "2030", "2040", "2050"]
LIBELLES_AXE = {"reference": "1991-2020", "2030": "2030", "2040": "2040", "2050": "2050"}


def _arrondi(valeur, ecart=None):
    """Valeur lisible pour une graduation (pas de « 1452.37 » sur l'axe).
    Le nombre de décimales dépend de l'écart entre les valeurs : sur un petit écart (0,02 à 0,1 jour de gel),
    il faut des décimales, sinon toutes les graduations s'afficheraient « 0.0 »."""
    if ecart is None:
        ecart = abs(valeur)
    if ecart >= 10:
        return f"{valeur:.0f}"
    if ecart >= 1:
        return f"{valeur:.1f}"
    return f"{valeur:.2f}"


def dessiner_courbe(courbe):
    """Renvoie tout ce qu'il faut au template pour dessiner la courbe, ou None s'il n'y a aucun point."""
    points = [p for p in courbe.get("points", [])
              if p.get("horizon") in HORIZONS_AXE and p.get("min") is not None]
    if not points:
        return None

    # Échelle verticale : de la plus petite à la plus grande valeur, avec 10 % de marge
    valeurs = [v for p in points for v in (p["min"], p["max"])]
    bas, haut = min(valeurs), max(valeurs)
    if bas == haut:                                  # une seule valeur : on évite une division par zéro
        bas, haut = bas - 1, haut + 1
    marge = (haut - bas) * 0.1
    bas, haut = bas - marge, haut + marge

    largeur_utile = LARGEUR - MARGE_GAUCHE - MARGE_DROITE
    hauteur_utile = HAUTEUR - MARGE_HAUT - MARGE_BAS

    def x(horizon):
        return round(MARGE_GAUCHE + HORIZONS_AXE.index(horizon) * largeur_utile / (len(HORIZONS_AXE) - 1), 1)

    def y(valeur):
        return round(MARGE_HAUT + (haut - valeur) * hauteur_utile / (haut - bas), 1)

    # La bande : le haut (max) de gauche à droite, puis le bas (min) de droite à gauche
    contour = [(x(p["horizon"]), y(p["max"])) for p in points] + \
              [(x(p["horizon"]), y(p["min"])) for p in reversed(points)]
    bande = " ".join(f"{a},{b}" for a, b in contour)

    # Une ligne par modèle (seulement les horizons où ce modèle a une valeur)
    lignes = {}
    for modele in courbe.get("modeles", []):
        coords = [(x(p["horizon"]), y(p["par_modele"][modele]["valeur"])) for p in points
                  if modele in p.get("par_modele", {}) and p["par_modele"][modele]["valeur"] is not None]
        if len(coords) >= 2:
            lignes[modele] = " ".join(f"{a},{b}" for a, b in coords)

    marqueurs = [{"x": x(p["horizon"]), "y": y((p["min"] + p["max"]) / 2), "verdict": p.get("verdict"),
                  "horizon": LIBELLES_AXE[p["horizon"]], "min": p["min"], "max": p["max"]}
                 for p in points]

    ecart = (haut - bas) - 2 * marge             # écart réel entre la plus petite et la plus grande valeur
    graduations = [{"y": y(v), "texte": _arrondi(v, ecart)} for v in (bas + marge, (bas + haut) / 2, haut - marge)]
    axe = [{"x": x(h), "texte": LIBELLES_AXE[h]} for h in HORIZONS_AXE]

    # Texte pour les lecteurs d'écran (accessibilité) : la même information que le dessin
    unite = courbe.get("unite") or ""
    resume = " ; ".join(
        f"{m['horizon']} : {_arrondi(m['min'])}" + (f" à {_arrondi(m['max'])}" if m["min"] != m["max"] else "")
        + f" {unite}" for m in marqueurs)

    return {"largeur": LARGEUR, "hauteur": HAUTEUR, "bande": bande, "lignes": lignes, "marqueurs": marqueurs,
            "graduations": graduations, "axe": axe, "x_gauche": MARGE_GAUCHE, "x_droite": LARGEUR - MARGE_DROITE,
            "y_bas": HAUTEUR - MARGE_BAS, "resume": resume, "complet": courbe.get("complet", False)}