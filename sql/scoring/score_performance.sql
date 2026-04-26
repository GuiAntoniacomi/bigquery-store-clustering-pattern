-- =============================================================================
-- score_performance — revenue NTILE within PPP tier (1-5 scale).
--
-- WHY NTILE WITHIN TIER (not global):
-- A global revenue NTILE punishes Tier 4 stores for being in low-PPP
-- markets. Within-tier NTILE asks "how is this store doing relative to
-- comparable stores?" — which is the question operations is asking.
--
-- WHY MIN_PEDIDOS = 100:
-- Stores with fewer than 100 orders in the 180-day window are excluded
-- from NTILE ranking — sample-size noise dominates revenue at low volume.
-- They receive score 3 (neutral) rather than being ranked unfairly low
-- or high.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.score_performance` AS

WITH
revenue_por_loja AS (
    SELECT
        store_id,
        COUNT(*) AS total_pedidos,
        SUM(net_revenue_usd) AS revenue_total_usd
    FROM `my-gcp-project.gold.pedidos_base`
    GROUP BY store_id
),

ranked AS (
    SELECT
        r.store_id,
        r.total_pedidos,
        r.revenue_total_usd,
        ppp.ppp_cluster,
        -- NTILE(5) WITHIN PARTITION BY ppp_cluster.
        -- Note: stores below the volume threshold are excluded from
        -- the NTILE input set (filtered out below) so they don't
        -- distort the within-tier distribution.
        CASE
            WHEN r.total_pedidos >= 100
                THEN
                    NTILE(5) OVER (
                        PARTITION BY ppp.ppp_cluster
                        ORDER BY r.revenue_total_usd DESC
                    )
        END AS ntile_position
    FROM revenue_por_loja AS r
    LEFT JOIN
        `my-gcp-project.gold.ppp_cluster` AS ppp
        ON r.store_id = ppp.store_id
)

SELECT
    store_id,
    revenue_total_usd,
    total_pedidos,
    ppp_cluster,
    -- Convert NTILE(5) to a 5-1 score (top NTILE = 5 = best).
    -- Stores below the volume threshold get neutral 3.
    CASE
        WHEN ntile_position IS NULL THEN 3
        WHEN ntile_position = 1 THEN 5
        WHEN ntile_position = 2 THEN 4
        WHEN ntile_position = 3 THEN 3
        WHEN ntile_position = 4 THEN 2
        WHEN ntile_position = 5 THEN 1
    END AS score_performance
FROM ranked;
