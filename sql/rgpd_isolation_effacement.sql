-- Isolation et effacement RGPD des résultats associés à une identité.
-- Fact_Indicateur ne référence pas d'autres tables avec une clé étrangère :
-- les lignes liées à une session ou à un utilisateur sont ciblées directement.

SET @id_session_rgpd = 'session-test-a-remplacer';
SET @id_utilisateur_rgpd = 'utilisateur-test-a-remplacer';

-- Retrouver les indicateurs associés à une session.
SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul
FROM Fact_Indicateur
WHERE id_session = @id_session_rgpd
ORDER BY date_calcul, id_fait;

-- Retrouver les indicateurs associés à un utilisateur.
SELECT id_fait, id_session, id_utilisateur, indicateur, date_calcul
FROM Fact_Indicateur
WHERE id_utilisateur = @id_utilisateur_rgpd
ORDER BY date_calcul, id_fait;

