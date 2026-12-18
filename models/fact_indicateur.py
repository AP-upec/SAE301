import re

from sqlalchemy import text

from models.db import Session


_FORMAT_ID_SESSION = re.compile(r"[0-9a-fA-F]{32}\Z")


def lire_resultats_session(id_session: str) -> list[dict]:
    """Lit uniquement les indicateurs associés à l'identifiant de session fourni."""
    if not isinstance(id_session, str) or not _FORMAT_ID_SESSION.fullmatch(id_session):
        return []

    session = Session()
    try:
        resultat = session.execute(text("""
            SELECT t.horizon, co.code_insee, co.nom_commune,
                   c.code_culture, c.nom_culture, m.nom_modele,
                   f.indicateur, f.valeur,
                   f.unite, f.verdict, f.nb_annees, f.nb_jours_ignores,
                   f.date_calcul
            FROM Fact_Indicateur AS f
            JOIN Dim_Commune AS co ON co.code_insee = f.code_insee
            JOIN Dim_Culture AS c ON c.id_culture = f.id_culture
            JOIN Dim_Modele AS m ON m.id_modele = f.id_modele
            JOIN Dim_Temps AS t ON t.id_temps = f.id_temps
            WHERE f.id_session = :id_session
            ORDER BY f.date_calcul DESC, t.horizon, co.nom_commune,
                     c.nom_culture, f.indicateur
        """), {"id_session": id_session})
        return [dict(ligne) for ligne in resultat.mappings().all()]
    finally:
        session.close()