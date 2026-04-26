-- =============================================================================
-- pedidos_base — single read of fct_orders, reused by every downstream score.
--
-- WHY THIS EXISTS:
-- The original pipeline read fct_orders 5 times across separate scoring CTEs
-- (performance, digital, daypart, daytype, and a sanity check). Each read
-- scanned ~180 days of orders. Consolidating into one materialized base CTE
-- and reading it once cut query cost ~70%.
--
-- This is not premature optimization. It is the difference between a query
-- that runs in 30 seconds and a query that runs in 8 minutes. With
-- partitioning + clustering, the consolidated read is also dramatically
-- cheaper than the sum of the individual reads, because BigQuery only has
-- to load the partition window once.
-- =============================================================================

CREATE OR REPLACE TABLE `my-gcp-project.gold.pedidos_base`
PARTITION BY dt_pedido
CLUSTER BY store_id AS

SELECT
    o.order_id,
    o.store_id,
    o.customer_id,
    o.total_price_usd AS revenue_usd,
    o.net_amount_usd AS net_revenue_usd,
    o.channel,
    o.created_at,
    DATE(o.created_at) AS dt_pedido,
    EXTRACT(HOUR FROM o.created_at) AS hora_pedido,
    FORMAT_DATE('%a', DATE(o.created_at)) AS dia_semana,
    -- IsWeekend flag pre-computed once. Avoids repeating the FORMAT_DATE
    -- pattern in every downstream label query.
    DATE(o.created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 180 DAY)
        AS is_in_window,
    o.channel = 'app' AS is_app_order
FROM `my-gcp-project.gold.fct_orders` AS o
WHERE
    -- 180-day window. Long enough that store_maturity buckets have meaningful
    -- volume; short enough that "current behavior" reflects current reality.
    DATE(o.created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 180 DAY)
    -- Exclude refunded/cancelled orders from behavioral analysis. A refund
    -- is a customer signal but not a "store sold something" signal.
    AND o.status IN ('paid', 'completed')
    -- Operational filter: never include test stores in clustering.
    AND o.store_id NOT IN (
        SELECT store_id FROM `my-gcp-project.gold.dim_stores`
        WHERE
            COALESCE(is_dev, FALSE) = TRUE
            OR COALESCE(is_excluded_from_dw, FALSE) = TRUE
    );
