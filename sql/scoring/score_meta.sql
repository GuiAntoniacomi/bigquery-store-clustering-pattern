-- =============================================================================
-- score_meta — target attainment score (1-5 scale).
--
-- Target attainment is a different question from raw performance.
-- A Tier 1 store hitting 80% of its (high) target may be more concerning
-- than a Tier 4 store hitting 110% of its (low) target. Score them on
-- attainment-percentage, not revenue.
--
-- ATTAINMENT BUCKETS:
-- - 110%+ → 5 (clearly outperforming, target may need revision)
-- - 95% to 110% → 4 (on target with healthy margin)
-- - 85% to 95%  → 3 (minor underperformance, watch but no action)
-- - 75% to 85%  → 2 (notable underperformance, action required)
-- - < 75%       → 1 (serious underperformance, intervention)
-- - NULL target → 3 (no target set; neutral)
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.score_meta` AS

WITH
pedidos_no_periodo AS (
    SELECT
        store_id,
        DATE_TRUNC(dt_pedido, MONTH) AS mes_referencia,
        SUM(net_revenue_usd) AS revenue_mes_usd
    FROM `my-gcp-project.gold.pedidos_base`
    GROUP BY store_id, mes_referencia
),

media_atingimento AS (
    SELECT
        p.store_id,
        -- Cap each month's attainment at 200% so a single outlier month
        -- doesn't dominate the average. Real systems do this; without
        -- a cap, one big-launch month buries 5 mediocre months.
        AVG(LEAST(SAFE_DIVIDE(p.revenue_mes_usd, t.target_revenue_usd), 2.0))
            AS pct_atingimento
    FROM pedidos_no_periodo AS p
    LEFT JOIN `my-gcp-project.gold.fct_targets` AS t
        ON
            p.store_id = t.store_id
            AND p.mes_referencia = t.month_reference
    WHERE t.target_revenue_usd > 0
    GROUP BY p.store_id
)

SELECT
    s.store_id,
    m.pct_atingimento,
    CASE
        WHEN m.pct_atingimento IS NULL THEN 3   -- no target set
        WHEN m.pct_atingimento >= 1.10 THEN 5
        WHEN m.pct_atingimento >= 0.95 THEN 4
        WHEN m.pct_atingimento >= 0.85 THEN 3
        WHEN m.pct_atingimento >= 0.75 THEN 2
        ELSE 1
    END AS score_meta
FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN media_atingimento AS m ON s.store_id = m.store_id;
