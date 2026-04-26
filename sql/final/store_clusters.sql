-- =============================================================================
-- store_clusters — final assembled table consumed by Looker.
--
-- One row per store. Combines:
--   - PPP cluster (Tier 1-4 / Não Classificado)
--   - Store maturity (Ramp-Up / Young / Mature / Established)
--   - Behavioral labels (label_daypart, label_daytype)
--   - Component scores (1-5 each)
--   - Final health score (1-5 continuous)
--   - Health bucket (Excellent / Good / Watch / At Risk)
--
-- This is the table the operations dashboard reads. Refreshed daily.
-- =============================================================================

CREATE OR REPLACE TABLE `my-gcp-project.gold.store_clusters`
CLUSTER BY ppp_cluster, store_maturity AS

SELECT
    s.store_id,
    s.store_name,
    s.country_code,
    s.region,

    -- Classification (the "comparable cohort" key)
    ppp.ppp_cluster,
    mat.store_maturity,
    mat.store_age_days,
    dp.label_daypart,
    dt.label_daytype,

    -- Component scores
    hs.score_performance,
    hs.score_meta,
    hs.score_digital,
    hs.score_maturity,

    -- Final health score
    hs.health_score,

    -- Health bucket: opinionated cutoffs that match the operations review
    -- workflow. "Excellent" goes on the leaderboard; "At Risk" triggers an
    -- intervention call.
    CASE
        WHEN hs.health_score >= 4.0 THEN 'Excellent'
        WHEN hs.health_score >= 3.0 THEN 'Good'
        WHEN hs.health_score >= 2.0 THEN 'Watch'
        ELSE 'At Risk'
    END AS health_bucket,

    -- Audit trail: when did this row get computed?
    CURRENT_TIMESTAMP() AS computed_at

FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN `my-gcp-project.gold.ppp_cluster` AS ppp ON s.store_id = ppp.store_id
LEFT JOIN `my-gcp-project.gold.store_maturity` AS mat USING (store_id)
LEFT JOIN `my-gcp-project.gold.label_daypart` AS dp USING (store_id)
LEFT JOIN `my-gcp-project.gold.label_daytype` AS dt USING (store_id)
LEFT JOIN `my-gcp-project.gold.health_score` AS hs USING (store_id)
WHERE
-- Standard analytics filter: never include test or excluded stores.
    COALESCE(s.is_dev, FALSE) = FALSE
    AND COALESCE(s.is_excluded_from_dw, FALSE) = FALSE;
