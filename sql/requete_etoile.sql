SELECT
    f.id_fait,
    f.id_session,
    f.id_utilisateur,
    f.code_insee,
    c.nom_commune,
    c.latitude,
    c.longitude,
    cu.code_culture,
    cu.nom_culture,
    cu.t_base_c,
    cu.seuil_gel_c,
    cu.seuil_stress_thermique_c,
    cu.besoin_eau_mm,
    t.horizon,
    t.annee_debut,
    t.annee_fin,
    m.nom_modele,
    f.indicateur,
    f.valeur,
    f.unite,
    f.verdict,
    f.nb_annees,
    f.nb_jours_ignores,
    f.date_calcul
FROM Fact_Indicateur AS f
LEFT JOIN Dim_Commune AS c
    ON f.code_insee = c.code_insee
LEFT JOIN Dim_Culture AS cu
    ON f.id_culture = cu.id_culture
LEFT JOIN Dim_Temps AS t
    ON f.id_temps = t.id_temps
LEFT JOIN Dim_Modele AS m
    ON f.id_modele = m.id_modele
ORDER BY f.id_fait DESC;