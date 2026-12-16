-- =========================================================================
-- migration_sigma_et_cle_session.sql : passer la base DÉJÀ DÉPLOYÉE à la v4
-- SAÉ 3.01 « Climat & Cultures » : pôle DATA (jalon 4, sprint 2)
--
-- Ce que fait ce script, SANS supprimer aucune donnée :
--   1. id_session devient obligatoire dans Fact_Indicateur ;
--   2. la clé d'unicité uq_fact_metier contient maintenant id_session (une ligne par session
--      et par combinaison métier : deux visiteurs ne s'écrasent plus) ;
--   3. la table Ref_Bilan_Hydrique est créée (bilan hydrique de référence 1991-2020 par commune
--      et par modèle, pour le verdict du bilan hydrique en écarts-types).
--
-- NE PAS rejouer Script_v3.sql à la place : il supprime les tables (DROP TABLE).
--
-- Comment faire (phpMyAdmin d'AlwaysData) :
--   a. choisir la base dans la colonne de gauche (sinon erreur #1046), puis onglet SQL ;
--   b. lancer d'abord l'étape 0 seule : elle doit afficher 0 ;
--   c. lancer les étapes 1 à 4, une par une, et lire le message après chacune ;
--   d. lancer SHOW CREATE TABLE Fact_Indicateur; pour vérifier le résultat (à garder comme preuve) ;
--   e. remplir Ref_Bilan_Hydrique : python -m scripts.precalculer_references
-- =========================================================================


-- Étape 0 : des lignes sans id_session ? Doit afficher 0.
-- Si ce n'est pas 0, ne pas continuer : ces lignes sont des essais sans session ; les effacer
-- (DELETE FROM Fact_Indicateur WHERE id_session IS NULL;) seulement après accord de l'équipe.
SELECT COUNT(*) AS lignes_sans_session FROM Fact_Indicateur WHERE id_session IS NULL;


-- Étape 1 : id_session obligatoire
ALTER TABLE Fact_Indicateur MODIFY id_session VARCHAR(32) NOT NULL;

-- Étape 2 : un index propre à code_insee, car la clé étrangère fk_fact_commune s'appuyait
-- jusqu'ici sur l'ancienne clé d'unicité (qui commençait par code_insee) : sans cet index,
-- MySQL refuse de supprimer l'ancienne clé (erreur #1553).
ALTER TABLE Fact_Indicateur ADD INDEX idx_fact_commune (code_insee);

-- Étape 3 : remplacer la clé d'unicité
ALTER TABLE Fact_Indicateur DROP INDEX uq_fact_metier;
ALTER TABLE Fact_Indicateur ADD UNIQUE KEY uq_fact_metier
    (id_session, code_insee, id_culture, id_modele, id_temps, indicateur);

-- Étape 4 : la table du bilan hydrique de référence
CREATE TABLE IF NOT EXISTS Ref_Bilan_Hydrique (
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
