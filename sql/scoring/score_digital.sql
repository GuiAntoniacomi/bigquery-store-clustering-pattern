-- =============================================================================
-- score_digital — share of orders placed via app (1-5 scale).
--
-- WHY ONLY 5% WEIGHT IN THE FINAL HEALTH SCORE:
-- App-order share correlates only weakly with overall store health
-- (correlation ~0.04 in the original empirical analysis). It IS valuable
-- as a separate signal — high digital share predicts customer retention
-- and operational efficiency — but it should not dominate the ranking.
--
-- See docs/weighting-rationale.md for the empirical justification.
--
-- NEUTRAL FOR ZERO-APP STORES:
-- A store with pct_app_orders = 0 (no app integration in its market) gets
-- score 2 (slightly below neutral) — not 1. We do not want to penalize
-- stores in markets that don't yet have the app available.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.score_digital` AS

WITH
digital_share AS (
    SELECT
        store_id,
        COUNT(*) AS total_pedidos,
        SUM(IF(is_app_order, 1, 0)) AS pedidos_app,
        SAFE_DIVIDE(SUM(IF(is_app_order, 1, 0)), COUNT(*)) AS pct_app
    FROM `my-gcp-project.gold.pedidos_base`
    GROUP BY store_id
)

SELECT
    s.store_id,
    d.pct_app,
    CASE
        WHEN d.pct_app IS NULL OR d.pct_app = 0 THEN 2   -- market not on app
        WHEN d.pct_app >= 0.40 THEN 5
        WHEN d.pct_app >= 0.25 THEN 4
        WHEN d.pct_app >= 0.15 THEN 3
        WHEN d.pct_app >= 0.05 THEN 2
        ELSE 1
    END AS score_digital
FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN digital_share AS d ON s.store_id = d.store_id;
