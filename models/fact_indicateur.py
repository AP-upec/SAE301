"""
Persistance des résultats dans Fact_Indicateur (partie E du contrat).

Enregistre les résultats de calcul dans la base MySQL AlwaysData
via une requête UPSERT (INSERT ... ON DUPLICATE KEY UPDATE).
"""

from sqlalchemy import text
from models.db import Session


def enregistrer_resultat(resultat: dict) -> bool:
    """
    Enregistre un résultat d'indicateur dans Fact_Indicateur.
    Utilise UPSERT pour éviter les doublons sur la clé primaire composite.

    Retourne True si l'opération a réussi, False sinon.
    """
    session = Session()
    try:
        stmt = text("""
            INSERT INTO Fact_Indicateur (
                id_session, id_utilisateur, code_insee, id_culture, horizon, modele,
                indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores, date_calcul
            ) VALUES (
                :id_session, :id_utilisateur, :code_insee, :id_culture, :horizon, :modele,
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
            "horizon": resultat["horizon"],
            "modele": resultat["modele"],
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
            SELECT id_session, id_utilisateur, code_insee, id_culture, horizon, modele,
                   indicateur, valeur, unite, verdict, nb_annees, nb_jours_ignores, date_calcul
            FROM Fact_Indicateur
            WHERE id_session = :id_session
            ORDER BY indicateur, horizon, modele
        """)
        rows = session.execute(stmt, {"id_session": id_session}).fetchall()
        results = []
        for row in rows:
            results.append({
                "id_session": row[0],
                "id_utilisateur": row[1],
                "code_insee": row[2],
                "id_culture": row[3],
                "horizon": row[4],
                "modele": row[5],
                "indicateur": row[6],
                "valeur": float(row[7]) if row[7] is not None else None,
                "unite": row[8],
                "verdict": row[9],
                "nb_annees": row[10],
                "nb_jours_ignores": row[11],
                "date_calcul": row[12],
            })
        return results
    finally:
        session.close()
