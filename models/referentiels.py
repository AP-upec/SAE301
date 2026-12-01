"""
Lecture des référentiels (dimensions) dans la base : les listes de choix
proposées à l'utilisateur sur l'écran de sélection.
"""
from sqlalchemy import text

from models.db import Session


def lister_communes():
    """Renvoie la liste des communes de Dim_Commune : [(code_insee, nom_commune), ...]"""
    session = Session()
    try:
        lignes = session.execute(
            text("SELECT code_insee, nom_commune FROM Dim_Commune ORDER BY nom_commune")
        ).all()
    finally:
        session.close()
    return [(ligne.code_insee, ligne.nom_commune) for ligne in lignes]


def lister_cultures():
    """Renvoie la liste des cultures de Dim_Culture : [(code_culture, nom_culture), ...]"""
    session = Session()
    try:
        lignes = session.execute(
            text("SELECT code_culture, nom_culture FROM Dim_Culture ORDER BY nom_culture")
        ).all()
    finally:
        session.close()
    return [(ligne.code_culture, ligne.nom_culture) for ligne in lignes]