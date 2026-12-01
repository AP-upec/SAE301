from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from config import Config

# Un seul moteur pour toute l'application
engine = create_engine(Config.db_url(), pool_recycle=3600)

# Fabrique de sessions ; chaque requête HTTP utilisera sa propre session
Session = sessionmaker(bind=engine)


<<<<<<< HEAD
# ----------------------------------------------------------------------------
# Fonctions fournies par le pôle DATA (branche sql-data), utilisées par data/chaine.py
# ----------------------------------------------------------------------------
=======
>>>>>>> sql-data
def get_ids_dimensions(session, *, code_culture: str, nom_modele: str, horizon: str) -> tuple[int, int, int]:
    """Récupère (id_culture, id_modele, id_temps) depuis les tables de dimension."""
    id_culture = session.execute(
        text("SELECT id_culture FROM Dim_Culture WHERE code_culture = :code_culture"),
        {"code_culture": code_culture},
    ).scalar_one()

    id_modele = session.execute(
        text("SELECT id_modele FROM Dim_Modele WHERE nom_modele = :nom_modele"),
        {"nom_modele": nom_modele},
    ).scalar_one()

    id_temps = session.execute(
        text("SELECT id_temps FROM Dim_Temps WHERE horizon = :horizon"),
        {"horizon": horizon},
    ).scalar_one()

    return id_culture, id_modele, id_temps


def enregistrer_fact_indicateur(
    *,
    id_session: str,
    id_utilisateur: str | None,
    code_insee: str,
    code_culture: str,
    nom_modele: str,
    horizon: str,
    indicateur: str,
    valeur: float | None,
    unite: str | None,
    verdict: str | None,
    nb_annees: int,
    nb_jours_ignores: int,
) -> None:
    """Supprime puis insère une ligne dans Fact_Indicateur au sein d'une transaction."""
    with Session() as session:
        with session.begin():
            id_culture, id_modele, id_temps = get_ids_dimensions(
                session,
                code_culture=code_culture,
                nom_modele=nom_modele,
                horizon=horizon,
            )

            session.execute(
                text("""
                    DELETE FROM Fact_Indicateur
                    WHERE code_insee = :code_insee
                      AND id_culture = :id_culture
                      AND id_modele  = :id_modele
                      AND id_temps   = :id_temps
                      AND indicateur = :indicateur
                """),
                {
                    "code_insee": code_insee,
                    "id_culture": id_culture,
                    "id_modele": id_modele,
                    "id_temps": id_temps,
                    "indicateur": indicateur,
                },
            )

            session.execute(
                text("""
                    INSERT INTO Fact_Indicateur (
                        id_session, id_utilisateur, code_insee, id_culture, id_modele,
                        id_temps, indicateur, valeur, unite, verdict,
                        nb_annees, nb_jours_ignores, date_calcul
                    ) VALUES (
                        :id_session, :id_utilisateur, :code_insee, :id_culture, :id_modele,
                        :id_temps, :indicateur, :valeur, :unite, :verdict,
                        :nb_annees, :nb_jours_ignores, NOW()
                    )
                """),
                {
                    "id_session": id_session,
                    "id_utilisateur": id_utilisateur,
                    "code_insee": code_insee,
                    "id_culture": id_culture,
                    "id_modele": id_modele,
                    "id_temps": id_temps,
                    "indicateur": indicateur,
                    "valeur": valeur,
                    "unite": unite,
                    "verdict": verdict,
                    "nb_annees": nb_annees,
                    "nb_jours_ignores": nb_jours_ignores,
                },
            )