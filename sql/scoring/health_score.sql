-- =============================================================================
-- health_score — weighted combination of all 1-5 scoring components.
--
-- FORMULA:
--   health_score = 0.35 * score_performance
--                + 0.40 * score_meta
--                + 0.05 * score_digital
--                + 0.20 * score_maturity
--
-- Result is on a continuous 1-5 scale (e.g. 3.42).
--
-- WEIGHTS RATIONALE (see docs/weighting-rationale.md for full justification):
-- - 35% performance: revenue is what pays the bills, but it isn't the
--   whole picture, so it doesn't dominate.
-- - 40% target attainment: target attainment is the closest proxy for
--   "is this store managing well given its context?". Slightly heavier
--   than raw performance because it's already context-normalized.
-- - 5%  digital adoption: low correlation (~0.04) with overall health.
--   Worth signaling but not weighting heavily.
-- - 20% maturity: a soft factor that prevents new stores from being
--   ranked unfairly low.
--
-- Sum of weights = 1.0 by construction.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.health_score` AS

SELECT
    s.store_id,

    -- Component scores (each 1-5)
    COALESCE(sp.score_performance, 3) AS score_performance,
    COALESCE(sm.score_meta, 3) AS score_meta,
    COALESCE(sd.score_digital, 2) AS score_digital,
    COALESCE(mat.score_maturity, 3) AS score_maturity,

    -- Weighted health score (1-5 continuous)
    ROUND(
        0.35 * COALESCE(sp.score_performance, 3)
        + 0.40 * COALESCE(sm.score_meta, 3)
        + 0.05 * COALESCE(sd.score_digital, 2)
        + 0.20 * COALESCE(mat.score_maturity, 3),
        2
    ) AS health_score

FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN
    `my-gcp-project.gold.score_performance` AS sp
    ON s.store_id = sp.store_id
LEFT JOIN `my-gcp-project.gold.score_meta` AS sm USING (store_id)
LEFT JOIN `my-gcp-project.gold.score_digital` AS sd USING (store_id)
LEFT JOIN `my-gcp-project.gold.store_maturity` AS mat USING (store_id);
