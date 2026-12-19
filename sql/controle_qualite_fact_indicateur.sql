-- Contrôles qualité en lecture seule de Fact_Indicateur
-- Gel (décision 15 du contrat) : moins de 1 jour par an = viable, de 1 à 3 jours = à risque, au-delà = non viable.
-- Stress thermique : jusqu'à 5 jours = viable, jusqu'à 15 jours = à risque, au-delà = non viable.
-- La fenêtre de calcul du 1er avril au 31 octobre contient au maximum 214 jours (le gel de l'olivier, de novembre à mars, et la chaleur du blé, de mai à juillet, en comptent moins).

SELECT
    indicateur,
    COUNT(*) AS nb_lignes,
    SUM(valeur IS NULL) AS nb_valeurs_nulles,
    ROUND(100 * SUM(valeur IS NULL) / NULLIF(COUNT(*), 0), 2) AS taux_nulles_pct,
    SUM(unite IS NULL OR unite = '') AS nb_unites_absentes,
    SUM(verdict IS NULL OR verdict = '') AS nb_verdicts_absents
FROM Fact_Indicateur
GROUP BY indicateur
ORDER BY indicateur;

SELECT id_fait, indicateur, valeur, unite, verdict
FROM Fact_Indicateur
WHERE valeur IS NULL
   OR unite IS NULL OR unite = ''
   OR verdict IS NULL OR verdict = ''
ORDER BY id_fait;

SELECT id_fait, indicateur, valeur, unite
FROM Fact_Indicateur
WHERE (indicateur IN ('jours_gel', 'stress_thermique') AND unite <> 'jours')
   OR (indicateur = 'gdd' AND unite <> '°C·j')
   OR (indicateur = 'bilan_hydrique' AND unite <> 'mm')
   OR indicateur NOT IN (
       'jours_gel', 'gdd', 'stress_thermique',
       'bilan_hydrique', 'viabilite'
   )
ORDER BY id_fait;

SELECT id_fait, indicateur, valeur, unite
FROM Fact_Indicateur
WHERE (indicateur IN ('jours_gel', 'stress_thermique', 'gdd') AND valeur < 0)
   OR (indicateur IN ('jours_gel', 'stress_thermique') AND valeur > 214)
ORDER BY id_fait;

SELECT id_fait, indicateur, valeur, verdict
FROM Fact_Indicateur
WHERE verdict NOT IN ('viable', 'a_risque', 'non_viable')
ORDER BY id_fait;

SELECT id_fait, valeur, verdict
FROM Fact_Indicateur
WHERE indicateur = 'jours_gel'
  AND (
       (valeur < 1 AND verdict <> 'viable')
    OR (valeur >= 1 AND valeur <= 3 AND verdict <> 'a_risque')
    OR (valeur > 3 AND verdict <> 'non_viable')
  )
ORDER BY id_fait;

SELECT id_fait, valeur, verdict
FROM Fact_Indicateur
WHERE indicateur = 'stress_thermique'
  AND (
       (valeur <= 5 AND verdict <> 'viable')
    OR (valeur > 5 AND valeur <= 15 AND verdict <> 'a_risque')
    OR (valeur > 15 AND verdict <> 'non_viable')
  )
ORDER BY id_fait;