-- =========================================================================
-- controle_jointure_communes.sql : la jointure Fact_Indicateur <-> Dim_Commune est-elle propre ?
-- SAÉ 3.01 « Climat & Cultures » : pôle DATA (S50, Arthy)
--
-- À lancer sur sae_301 (phpMyAdmin d'AlwaysData), requête par requête. Lecture seule : aucune modification.
-- Résultat attendu : les contrôles 1, 2, 3 et 5 ne renvoient AUCUNE ligne ; le 4 donne deux lignes identiques
-- (même type, même longueur, même jeu de caractères, même interclassement) ; le 6 donne deux nombres égaux.
-- Si un contrôle renvoie des lignes : noter lesquelles dans la fiche de revue de sprint.
-- =========================================================================


-- -------------------------------------------------------------------------
-- 1. Codes INSEE mal formés dans Dim_Commune (attendu : 5 caractères, ex. « 05023 », ou 2A/2B pour la Corse)
-- -------------------------------------------------------------------------
SELECT code_insee, LENGTH(code_insee) AS longueur, nom_commune
FROM Dim_Commune
WHERE code_insee NOT REGEXP '^[0-9][0-9AB][0-9]{3}$';


-- -------------------------------------------------------------------------
-- 2. Idem dans la table de faits
-- -------------------------------------------------------------------------
SELECT DISTINCT code_insee, LENGTH(code_insee) AS longueur
FROM Fact_Indicateur
WHERE code_insee NOT REGEXP '^[0-9][0-9AB][0-9]{3}$';


-- -------------------------------------------------------------------------
-- 3. Lignes de faits sans commune correspondante (orphelines)
--    La clé étrangère l'interdit en principe ; ce contrôle le prouve.
-- -------------------------------------------------------------------------
SELECT f.id_fait, f.code_insee
FROM Fact_Indicateur AS f
LEFT JOIN Dim_Commune AS c ON c.code_insee = f.code_insee
WHERE c.code_insee IS NULL;


-- -------------------------------------------------------------------------
-- 4. Type, jeu de caractères et interclassement de code_insee des deux côtés de la jointure
--    (le contrat v1.2 prévoit utf8mb4_uca1400_ai_ci : s'il diffère, la jointure peut échouer avec
--     « Illegal mix of collations » ou comparer « é » et « e » comme égaux)
-- -------------------------------------------------------------------------
SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, CHARACTER_SET_NAME, COLLATION_NAME
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND COLUMN_NAME = 'code_insee'
  AND TABLE_NAME IN ('Dim_Commune', 'Fact_Indicateur');


-- -------------------------------------------------------------------------
-- 5. Communes sans coordonnées : elles n'apparaîtront pas sur la carte
-- -------------------------------------------------------------------------
SELECT code_insee, nom_commune, latitude, longitude
FROM Dim_Commune
WHERE latitude IS NULL OR longitude IS NULL
   OR latitude  NOT BETWEEN 41 AND 52      -- France métropolitaine
   OR longitude NOT BETWEEN -5.5 AND 10;


-- -------------------------------------------------------------------------
-- 6. La jointure ne perd aucune ligne : les deux nombres doivent être égaux
-- -------------------------------------------------------------------------
SELECT
    (SELECT COUNT(*) FROM Fact_Indicateur) AS lignes_de_faits,
    (SELECT COUNT(*) FROM Fact_Indicateur AS f
        INNER JOIN Dim_Commune AS c ON c.code_insee = f.code_insee) AS lignes_apres_jointure;


-- -------------------------------------------------------------------------
-- 7. Couverture de la carte : pour chaque commune, culture et horizon, combien de modèles et de lignes ?
--    Une commune absente d'une combinaison s'affichera « non calculée » sur la carte.
--    Attendu pour la fourchette : au moins 2 modèles, et 5 lignes par modèle (4 indicateurs + viabilité).
-- -------------------------------------------------------------------------
SELECT
    c.code_insee,
    c.nom_commune,
    cu.code_culture,
    t.horizon,
    COUNT(DISTINCT f.id_modele) AS nb_modeles,
    COUNT(*)                    AS nb_lignes
FROM Fact_Indicateur AS f
INNER JOIN Dim_Commune AS c  ON c.code_insee  = f.code_insee
INNER JOIN Dim_Culture AS cu ON cu.id_culture = f.id_culture
INNER JOIN Dim_Temps   AS t  ON t.id_temps    = f.id_temps
GROUP BY c.code_insee, c.nom_commune, cu.code_culture, t.horizon, t.annee_debut
ORDER BY cu.code_culture, t.annee_debut, c.code_insee;


-- -------------------------------------------------------------------------
-- 8. Communes qui n'ont AUCUN résultat enregistré (à calculer avant la démo)
-- -------------------------------------------------------------------------
SELECT c.code_insee, c.nom_commune
FROM Dim_Commune AS c
LEFT JOIN Fact_Indicateur AS f ON f.code_insee = c.code_insee
WHERE f.id_fait IS NULL
ORDER BY c.code_insee;
