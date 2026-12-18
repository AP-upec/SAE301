-- CREATE DATABASE climat_cultures CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
-- USE climat_cultures;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS Ref_Bilan_Hydrique;
DROP TABLE IF EXISTS Fact_Indicateur;
DROP TABLE IF EXISTS Dim_Culture;
DROP TABLE IF EXISTS Dim_Commune;
DROP TABLE IF EXISTS Dim_Temps;
DROP TABLE IF EXISTS Dim_Modele;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE Dim_Culture (
    id_culture               INT PRIMARY KEY AUTO_INCREMENT,
    code_culture             VARCHAR(50) NOT NULL UNIQUE,
    nom_culture              VARCHAR(100) NOT NULL,
    t_base_c                 DOUBLE,
    plafond_gdd_c            DOUBLE,
    gdd_maturite_cj          DOUBLE,
    seuil_gel_c              DOUBLE,
    seuil_stress_thermique_c DOUBLE,
    besoin_eau_mm            DOUBLE,
    t_optimale_min_c         DOUBLE,
    t_optimale_max_c         DOUBLE
);

CREATE TABLE Dim_Commune (
    code_insee  VARCHAR(5) PRIMARY KEY,
    nom_commune VARCHAR(150) NOT NULL,
    latitude    DOUBLE,
    longitude   DOUBLE
);

CREATE TABLE Dim_Modele (
    id_modele  INT PRIMARY KEY AUTO_INCREMENT,
    nom_modele VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE Dim_Temps (
    id_temps    INT PRIMARY KEY,
    horizon     VARCHAR(20) NOT NULL UNIQUE,
    annee_debut INT NOT NULL,
    annee_fin   INT NOT NULL
);

CREATE TABLE Fact_Indicateur (
    id_fait          INT PRIMARY KEY AUTO_INCREMENT,
    id_session       VARCHAR(32) NOT NULL,
    id_utilisateur   VARCHAR(50),
    code_insee       VARCHAR(5) NOT NULL,
    id_culture       INT NOT NULL,
    id_modele        INT NOT NULL,
    id_temps         INT NOT NULL,
    indicateur       VARCHAR(50) NOT NULL,
    valeur           DOUBLE,
    unite            VARCHAR(20),
    verdict          VARCHAR(20),
    nb_annees        INT NOT NULL,
    nb_jours_ignores INT NOT NULL,
    date_calcul      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_fact_session (id_session),
    INDEX idx_fact_commune (code_insee),
    -- Une ligne par session et par combinaison métier : deux visiteurs ne s'écrasent plus
    -- (décision d'équipe du 10/12/2026) et l'effacement d'une session ne touche que ses lignes.
    UNIQUE KEY uq_fact_metier (
        id_session,
        code_insee,
        id_culture,
        id_modele,
        id_temps,
        indicateur
    ),

    CONSTRAINT fk_fact_commune FOREIGN KEY (code_insee)
        REFERENCES Dim_Commune(code_insee),
    CONSTRAINT fk_fact_culture FOREIGN KEY (id_culture)
        REFERENCES Dim_Culture(id_culture),
    CONSTRAINT fk_fact_modele FOREIGN KEY (id_modele)
        REFERENCES Dim_Modele(id_modele),
    CONSTRAINT fk_fact_temps FOREIGN KEY (id_temps)
        REFERENCES Dim_Temps(id_temps)
);

-- Bilan hydrique de référence (1991-2020) : une ligne par commune et par modèle, précalculée par
-- python -m scripts.precalculer_references. Le verdict du bilan hydrique compare l'horizon choisi
-- à cette référence, en écarts-types (ecart_type_mm = variation du bilan d'une année à l'autre).
CREATE TABLE Ref_Bilan_Hydrique (
    code_insee     VARCHAR(5) NOT NULL,
    id_modele      INT NOT NULL,
    bilan_moyen_mm DOUBLE NOT NULL,
    ecart_type_mm  DOUBLE NOT NULL,
    nb_annees      INT NOT NULL,
    date_calcul    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (code_insee, id_modele),
    CONSTRAINT fk_ref_commune FOREIGN KEY (code_insee)
        REFERENCES Dim_Commune(code_insee),
    CONSTRAINT fk_ref_modele FOREIGN KEY (id_modele)
        REFERENCES Dim_Modele(id_modele)
);

-- =========================================================================
-- Peuplement des dimensions
-- =========================================================================

INSERT INTO Dim_Temps (id_temps, horizon, annee_debut, annee_fin) VALUES
    (1, 'reference', 1991, 2020),
    (2, '2030',      2021, 2030),
    (3, '2040',      2031, 2040),
    (4, '2050',      2041, 2050);

INSERT INTO Dim_Culture (
    code_culture, nom_culture, t_base_c, plafond_gdd_c, gdd_maturite_cj,
    seuil_gel_c, seuil_stress_thermique_c, besoin_eau_mm, t_optimale_min_c, t_optimale_max_c
) VALUES
    ('ble_tendre',     'Blé tendre',     0.0,  NULL, 2150.0, -4.0, 25.0, 500.0, 15.0, 22.0),
    ('mais_grain',     'Maïs grain',     6.0,  30.0, 1600.0,  0.0, 35.0, 495.0, 20.0, 30.0),
    ('tournesol',      'Tournesol',      6.0,  NULL, 1550.0, -1.0, 34.0, 420.0, 20.0, 28.0),
    ('vigne',          'Vigne',          10.0, NULL, 1300.0, -2.0, 35.0, 400.0, 25.0, 30.0),
    ('pomme_de_terre', 'Pomme de terre', 6.0,  NULL, 1500.0, -2.0, 28.0, 600.0, 15.0, 20.0),
    ('olivier',        'Olivier',        10.0, NULL, NULL,   -8.0, 40.0, 300.0, 25.0, 32.0);

INSERT INTO Dim_Commune (code_insee, nom_commune, latitude, longitude) VALUES
    ('05023', 'Briançon',    44.9000,  6.6400),
    ('21231', 'Dijon',       47.3200,  5.0400),
    ('29019', 'Brest',       48.3900, -4.4900),
    ('31555', 'Toulouse',    43.6000,  1.4400),
    ('33063', 'Bordeaux',    44.8400, -0.5800),
    ('34172', 'Montpellier', 43.6100,  3.8800),
    ('35238', 'Rennes',      48.1100, -1.6800),
    ('45234', 'Orléans',     47.9000,  1.9000),
    ('51454', 'Reims',       49.2583,  4.0317),
    ('54395', 'Nancy',       48.6900,  6.1800);

INSERT INTO Dim_Modele (nom_modele) VALUES
    ('CMCC_CM2_VHR4'),
    ('FGOALS_f3_H'),
    ('HiRAM_SIT_HR'),
    ('MRI_AGCM3_2_S'),
    ('EC_Earth3P_HR'),
    ('MPI_ESM1_2_XR'),
    ('NICAM16_8S');