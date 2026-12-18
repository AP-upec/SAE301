from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from config import Config

# Un seul moteur pour toute l'application
engine = create_engine(Config.db_url(), pool_recycle=3600)

# Fabrique de sessions ; chaque requête HTTP utilisera sa propre session
Session = sessionmaker(bind=engine)

# ----------------------------------------------------------------------------
# Fonctions fournies par le pôle DATA (branche sql-data), utilisées par data/chaine.py
# ----------------------------------------------------------------------------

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
    """Supprime puis insère une ligne dans Fact_Indicateur au sein d'une transaction.

    La clé d'unicité contient id_session : on ne remplace que la ligne de LA MÊME session, donc deux
    visiteurs qui calculent la même combinaison gardent chacun leur ligne."""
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
                    WHERE id_session = :id_session
                      AND code_insee = :code_insee
                      AND id_culture = :id_culture
                      AND id_modele  = :id_modele
                      AND id_temps   = :id_temps
                      AND indicateur = :indicateur
                """),
                {
                    "id_session": id_session,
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


def enregistrer_reference_bilan(
    *,
    code_insee: str,
    nom_modele: str,
    bilan_moyen_mm: float,
    ecart_type_mm: float,
    nb_annees: int,
) -> None:
    """Remplace (suppression puis insertion, en une transaction) la ligne de Ref_Bilan_Hydrique
    d'une commune et d'un modèle : bilan hydrique moyen de 1991-2020 et son écart-type d'une année à l'autre.
    Utilisé par scripts/precalculer_references.py."""
    with Session() as session:
        with session.begin():
            id_modele = session.execute(
                text("SELECT id_modele FROM Dim_Modele WHERE nom_modele = :nom_modele"),
                {"nom_modele": nom_modele},
            ).scalar_one()

            session.execute(
                text("""
                    DELETE FROM Ref_Bilan_Hydrique
                    WHERE code_insee = :code_insee AND id_modele = :id_modele
                """),
                {"code_insee": code_insee, "id_modele": id_modele},
            )

            session.execute(
                text("""
                    INSERT INTO Ref_Bilan_Hydrique (
                        code_insee, id_modele, bilan_moyen_mm, ecart_type_mm, nb_annees, date_calcul
                    ) VALUES (
                        :code_insee, :id_modele, :bilan_moyen_mm, :ecart_type_mm, :nb_annees, NOW()
                    )
                """),
                {
                    "code_insee": code_insee,
                    "id_modele": id_modele,
                    "bilan_moyen_mm": bilan_moyen_mm,
                    "ecart_type_mm": ecart_type_mm,
                    "nb_annees": nb_annees,
                },
            )

def lire_serie_indicateur(
    *,
    id_session: str,
    code_insee: str,
    code_culture: str,
    indicateur: str,
    nom_modele: str,
) -> list[dict]:
    """Lit les valeurs disponibles d'un indicateur pour une session,
    triées chronologiquement.
    """
    indicateurs_tracables = {
        "jours_gel",
        "gdd",
        "stress_thermique",
        "bilan_hydrique",
    }
    if indicateur not in indicateurs_tracables:
        raise ValueError(f"Indicateur non traçable : {indicateur}")

    requete = text("""
        SELECT
            c.code_insee,
            c.nom_commune,
            cu.code_culture,
            cu.nom_culture,
            f.indicateur,
            t.horizon,
            t.annee_debut,
            t.annee_fin,
            f.valeur,
            f.unite,
            f.verdict
        FROM Fact_Indicateur AS f
        JOIN Dim_Commune AS c ON c.code_insee = f.code_insee
        JOIN Dim_Culture AS cu ON cu.id_culture = f.id_culture
        JOIN Dim_Temps AS t ON t.id_temps = f.id_temps
        JOIN Dim_Modele AS m ON m.id_modele = f.id_modele
        WHERE f.id_session = :id_session
          AND c.code_insee = :code_insee
          AND cu.code_culture = :code_culture
          AND f.indicateur = :indicateur
          AND m.nom_modele = :nom_modele
        ORDER BY t.annee_debut
    """)

    with Session() as session:
        lignes = session.execute(
            requete,
            {
                "id_session": id_session,
                "code_insee": code_insee,
                "code_culture": code_culture,
                "indicateur": indicateur,
                "nom_modele": nom_modele,
            },
        ).mappings().all()

    return [dict(ligne) for ligne in lignes]
