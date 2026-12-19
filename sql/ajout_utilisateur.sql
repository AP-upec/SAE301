-- =========================================================================
-- ajout_utilisateur.sql : table des comptes utilisateurs (pôle DATA)
-- SAÉ 3.01 « Climat & Cultures »
--
-- À lancer UNE FOIS dans phpMyAdmin (onglet SQL de la base sae_301).
-- ATTENTION : ne PAS l'ajouter à Script_v3.sql. Ce script-là commence par des DROP TABLE :
-- le rejouer effacerait Fact_Indicateur (donc le précalcul de la carte). Celui-ci ne touche à aucune autre table.
-- CREATE TABLE IF NOT EXISTS : le relancer ne fait rien de mal.
--
-- RGPD (à valider avec Amir) : seules les données strictement nécessaires sont gardées.
--   - email               : identifiant de connexion ;
--   - mot_de_passe_hash   : EMPREINTE du mot de passe (jamais le mot de passe lui-même) ;
--   - id_utilisateur      : identifiant aléatoire SANS lien avec l'e-mail ; c'est lui, et lui seul, qui est écrit dans
--                           Fact_Indicateur.id_utilisateur ;
--   - consentement_le     : date d'acceptation de la politique de confidentialité.
-- =========================================================================
CREATE TABLE IF NOT EXISTS Utilisateur (
    id_utilisateur    VARCHAR(50)  PRIMARY KEY,
    email             VARCHAR(254) NOT NULL UNIQUE,
    mot_de_passe_hash VARCHAR(255) NOT NULL,
    date_creation     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    consentement_le   DATETIME     NOT NULL
);

-- Vérification (doit renvoyer les 5 colonnes) :
-- SHOW COLUMNS FROM Utilisateur;
