-- RGPD : isolation (voir les données d'une personne) et effacement (droit à l'effacement).
--
-- À lancer À LA MAIN (phpMyAdmin ou client MySQL), quand une personne demande à voir ou à
-- effacer ses données (adresse de contact et délai de réponse : voir la conception RGPD).
--
-- Pourquoi c'est sûr :
--   * la clé de Fact_Indicateur contient id_session (décision d'équipe du 10/12/2026) :
--     chaque visiteur a SES lignes, effacer une session ne touche jamais celles des autres ;
--   * les lignes de précalcul (carte, courbes) ont l'identifiant de session « precalcul-carte » :
--     elles n'appartiennent à personne et ne s'effacent jamais ici (garde-fou NOT LIKE 'precalcul%') ;
--   * chaque DELETE a un WHERE : aucune requête ne peut vider la table.
--
-- Mode d'emploi :
--   1. remplacer les deux valeurs juste en dessous (les valeurs d'exemple ne correspondent à rien :
--      lancer le fichier tel quel n'efface donc rien) ;
--   2. lancer la partie 1 pour voir ce qui est détenu ;
--   3. lancer la partie 2 (visiteur sans compte) et / ou la partie 3 (compte) selon la demande ;
--   4. lancer la partie 4 : les trois nombres doivent valoir 0.

SET @id_session_rgpd = 'session-test-a-remplacer';
SET @id_utilisateur_rgpd = 'utilisateur-test-a-remplacer';

-- 1. ISOLATION : retrouver les indicateurs d'une session, puis ceux d'un compte.
SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul
FROM Fact_Indicateur
WHERE id_session = @id_session_rgpd
ORDER BY date_calcul, id_fait;

SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul
FROM Fact_Indicateur
WHERE id_utilisateur = @id_utilisateur_rgpd
ORDER BY date_calcul, id_fait;

-- 2. EFFACEMENT d'un visiteur sans compte : toutes les lignes de sa session.
DELETE FROM Fact_Indicateur
WHERE id_session = @id_session_rgpd
  AND id_session NOT LIKE 'precalcul%';

-- 3. EFFACEMENT d'un compte : ses résultats, puis le compte (e-mail et mot de passe chiffré).
--    Même effet que la fonction supprimer_utilisateur du site.
DELETE FROM Fact_Indicateur
WHERE id_utilisateur = @id_utilisateur_rgpd
  AND id_session NOT LIKE 'precalcul%';

DELETE FROM Utilisateur
WHERE id_utilisateur = @id_utilisateur_rgpd;

-- 4. VÉRIFICATION : les trois nombres doivent valoir 0.
SELECT
    (SELECT COUNT(*) FROM Fact_Indicateur WHERE id_session = @id_session_rgpd) AS lignes_de_la_session,
    (SELECT COUNT(*) FROM Fact_Indicateur WHERE id_utilisateur = @id_utilisateur_rgpd) AS lignes_du_compte,
    (SELECT COUNT(*) FROM Utilisateur WHERE id_utilisateur = @id_utilisateur_rgpd) AS comptes_restants;
