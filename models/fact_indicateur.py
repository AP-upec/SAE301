"""
Persistance des résultats dans Fact_Indicateur (partie E du contrat).

Enregistre les résultats de calcul dans la base MySQL AlwaysData
via une requête UPSERT (INSERT ... ON DUPLICATE KEY UPDATE).
"""

from sqlalchemy import text
from models.db import Session


def _resoudre_dimensions(session, resultat: dict):
    """Résout les clés de dimensions à partir du modèle et de la période."""
    try:
        annee_debut, annee_fin = (
            int(annee) for annee in resultat["periode"].split("-", 1)
        )
    except (KeyError, TypeError, ValueError):
        return None

    params = {
        "modele": resultat["modele"],
        "annee_debut": annee_debut,
        "annee_fin": annee_fin,
    }
    dimensions = session.execute(text("""
        SELECT dm.id_modele, dt.id_temps
        FROM Dim_Modele AS dm
        JOIN Dim_Temps AS dt
          ON dt.annee_debut = :annee_debut AND dt.annee_fin = :annee_fin
        WHERE dm.nom_modele = :modele
    """), params).first()
    if dimensions:
        return dimensions

    # La dimension déployée contient une ligne par année, pas par période.
    return session.execute(text("""
        SELECT dm.id_modele, dt.id_temps
        FROM Dim_Modele AS dm
        JOIN Dim_Temps AS dt ON dt.annee_fin = :annee_fin
        WHERE dm.nom_modele = :modele
        ORDER BY dt.id_temps
        LIMIT 1
    """), params).first()


def enregistrer_resultat(resultat: dict) -> bool:
    """
    Enregistre un résultat d'indicateur dans Fact_Indicateur.
    Utilise UPSERT pour éviter les doublons sur la clé primaire composite.

    Retourne True si l'opération a réussi, False sinon.
    """
    session = Session()
    try:
        dimensions = _resoudre_dimensions(session, resultat)
        if not dimensions:
            return False

        stmt = text("""
            INSERT INTO Fact_Indicateur (
                id_session, id_utilisateur, code_insee, id_culture, id_modele, id_temps,
                indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores, date_calcul
            ) VALUES (
                :id_session, :id_utilisateur, :code_insee, :id_culture, :id_modele, :id_temps,
                :indicateur, :valeur, :unite, :verdict, :nb_annees, :nb_jours_ignores, NOW()
            )
            ON DUPLICATE KEY UPDATE
                id_utilisateur = VALUES(id_utilisateur),
                valeur = VALUES(valeur),
                unite = VALUES(unite),
                verdict = VALUES(verdict),
                nb_annees = VALUES(nb_annees),
                nb_jours_ignores = VALUES(nb_jours_ignores),
                date_calcul = NOW()
        """)
        session.execute(stmt, {
            "id_session": resultat["id_session"],
            "id_utilisateur": resultat.get("id_utilisateur"),
            "code_insee": resultat["code_insee"],
            "id_culture": resultat["id_culture"],
            "id_modele": dimensions[0],
            "id_temps": dimensions[1],
            "indicateur": resultat["indicateur"],
            "valeur": resultat.get("valeur"),
            "unite": resultat.get("unite"),
            "verdict": resultat.get("verdict"),
            "nb_annees": resultat["nb_annees"],
            "nb_jours_ignores": resultat["nb_jours_ignores"],
        })
        session.commit()
        return True
    except Exception:
        session.rollback()
        return False
    finally:
        session.close()


def effacer_par_session(id_session: str) -> bool:
    """
    Supprime toutes les lignes associées à une session (conformité RGPD).
    """
    session = Session()
    try:
        stmt = text("DELETE FROM Fact_Indicateur WHERE id_session = :id_session")
        session.execute(stmt, {"id_session": id_session})
        session.commit()
        return True
    except Exception:
        session.rollback()
        return False
    finally:
        session.close()


def effacer_par_utilisateur(id_utilisateur: str) -> bool:
    """
    Supprime toutes les lignes associées à un utilisateur (suppression de compte).
    """
    session = Session()
    try:
        stmt = text("DELETE FROM Fact_Indicateur WHERE id_utilisateur = :id_utilisateur")
        session.execute(stmt, {"id_utilisateur": id_utilisateur})
        session.commit()
        return True
    except Exception:
        session.rollback()
        return False
    finally:
        session.close()


def get_resultats_session(id_session: str) -> list:
    """
    Récupère tous les résultats d'une session.
    """
    session = Session()
    try:
        stmt = text("""
            SELECT f.id_session, f.id_utilisateur, f.code_insee, f.id_culture,
                   c.nom_culture, t.annee_fin, m.nom_modele, f.indicateur, f.valeur,
                   f.unite, f.verdict, f.nb_annees, f.nb_jours_ignores, f.date_calcul
            FROM Fact_Indicateur AS f
            LEFT JOIN Dim_Culture AS c ON c.id_culture = f.id_culture
            LEFT JOIN Dim_Temps AS t ON t.id_temps = f.id_temps
            LEFT JOIN Dim_Modele AS m ON m.id_modele = f.id_modele
            WHERE f.id_session = :id_session
            ORDER BY f.indicateur, t.annee_fin, m.nom_modele
        """)
        rows = session.execute(stmt, {"id_session": id_session}).fetchall()
        results = []
        for row in rows:
            results.append({
                "id_session": row[0],
                "id_utilisateur": row[1],
                "code_insee": row[2],
                "id_culture": row[3],
                "nom_culture": row[4],
                "horizon": "reference" if row[5] == 2020 else str(row[5]),
                "modele": row[6],
                "indicateur": row[7],
                "valeur": float(row[8]) if row[8] is not None else None,
                "unite": row[9],
                "verdict": row[10],
                "nb_annees": row[11],
                "nb_jours_ignores": row[12],
                "date_calcul": row[13],
            })
        return results
    finally:
        session.close()
