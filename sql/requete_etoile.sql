-- =========================================================================
-- requete_etoile.sql : jointure en étoile sur Fact_Indicateur
-- SAÉ 3.01 « Climat & Cultures » : pôle DATA (jalon 3, sprint 1)
--
-- Schéma en étoile : la table de faits Fact_Indicateur est au centre,
-- et elle est reliée à ses quatre dimensions par des clés étrangères :
--     Dim_Commune  (code_insee)
--     Dim_Culture  (id_culture)
--     Dim_Modele   (id_modele)
--     Dim_Temps    (id_temps)
--
-- Chaque ligne de Fact_Indicateur est un indicateur calculé à partir d'une
-- série climatique de l'API (une commune, une culture, un modèle, un horizon)
-- pour UNE session de visiteur : la clé d'unicité contient id_session, donc deux
-- visiteurs qui calculent la même combinaison ont chacun leurs lignes. Les requêtes
-- affichent id_session (et la requête 2 regroupe par session) pour ne pas compter deux fois.
-- Ces requêtes remplacent les identifiants par les noms lisibles des
-- dimensions : elles servent à vérifier le contenu de la table de faits
-- et préparent les données de restitution.
-- À lancer sur la base (phpMyAdmin d'AlwaysData ou client MySQL) après le
-- script Script_v3.sql et après au moins un calcul depuis l'application.
-- =========================================================================


-- -------------------------------------------------------------------------
-- Requête 1 : la jointure en étoile (dimensions × indicateurs calculés)
-- Exemple sur le jeu de test : Reims, vigne, modèle MRI_AGCM3_2_S.
-- Pour voir toutes les lignes, supprimer les trois conditions du WHERE.
-- -------------------------------------------------------------------------
SELECT
    f.id_session,
    c.nom_commune,
    cu.nom_culture,
    m.nom_modele,
    t.horizon,
    f.indicateur,
    f.valeur,
    f.unite,
    f.verdict,
    f.nb_annees,
    f.nb_jours_ignores
FROM Fact_Indicateur AS f
JOIN Dim_Commune AS c  ON c.code_insee = f.code_insee
JOIN Dim_Culture AS cu ON cu.id_culture = f.id_culture
JOIN Dim_Modele  AS m  ON m.id_modele   = f.id_modele
JOIN Dim_Temps   AS t  ON t.id_temps    = f.id_temps
WHERE c.code_insee    = '51454'
  AND cu.code_culture = 'vigne'
  AND m.nom_modele    = 'MRI_AGCM3_2_S'
ORDER BY f.id_session, t.annee_debut, f.indicateur;


-- -------------------------------------------------------------------------
-- Requête 2 : synthèse des verdicts par session, commune, culture, modèle et horizon
-- Pour chaque combinaison, combien d'indicateurs sont viables, à risque ou
-- non viables. « viabilite » est exclu : c'est déjà le pire verdict des
-- quatre autres, il fausserait le décompte (4 indicateurs par ligne).
-- Le regroupement par session évite de compter deux fois une combinaison
-- calculée par deux visiteurs.
-- -------------------------------------------------------------------------
SELECT
    f.id_session,
    c.nom_commune,
    cu.nom_culture,
    m.nom_modele,
    t.horizon,
    SUM(f.verdict = 'viable')     AS nb_viables,
    SUM(f.verdict = 'a_risque')   AS nb_a_risque,
    SUM(f.verdict = 'non_viable') AS nb_non_viables,
    COUNT(*)                      AS nb_indicateurs
FROM Fact_Indicateur AS f
JOIN Dim_Commune AS c  ON c.code_insee  = f.code_insee
JOIN Dim_Culture AS cu ON cu.id_culture = f.id_culture
JOIN Dim_Modele  AS m  ON m.id_modele   = f.id_modele
JOIN Dim_Temps   AS t  ON t.id_temps    = f.id_temps
WHERE f.indicateur <> 'viabilite'
GROUP BY f.id_session, c.nom_commune, cu.nom_culture, m.nom_modele, t.horizon, t.annee_debut
ORDER BY f.id_session, c.nom_commune, cu.nom_culture, m.nom_modele, t.annee_debut;
