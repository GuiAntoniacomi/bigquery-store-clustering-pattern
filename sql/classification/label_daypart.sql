-- =============================================================================
-- label_daypart — time-of-day behavioral label per store.
--
-- A store dominated by morning traffic operates differently from one
-- dominated by lunch traffic — different staffing, different mix, different
-- benchmarks. This label gives operations a vocabulary for "stores like
-- this one" beyond country and tier.
--
-- DEFINITION:
-- For each store, compute the share of orders in each daypart bucket.
-- If any bucket exceeds 45% share, that bucket becomes the label.
-- Otherwise, the store is 'Distribuído' — no single dominant period.
--
-- The 45% threshold is empirical. At 50%, too few stores got labeled.
-- At 40%, the label became noisy.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.label_daypart` AS

WITH
-- Bucket each order's hour into a daypart.
pedidos_por_periodo AS (
    SELECT
        store_id,
        CASE
            WHEN hora_pedido BETWEEN 6 AND 10 THEN 'Manhã'
            WHEN hora_pedido BETWEEN 11 AND 14 THEN 'Almoço'
            WHEN hora_pedido BETWEEN 15 AND 18 THEN 'Tarde'
            WHEN hora_pedido BETWEEN 19 AND 22 THEN 'Noite'
            ELSE 'Madrugada'
        END AS periodo,
        COUNT(*) AS qtd_pedidos
    FROM `my-gcp-project.gold.pedidos_base`
    GROUP BY store_id, periodo
),

-- Compute the share of each daypart per store.
pct_por_periodo AS (
    SELECT
        store_id,
        periodo,
        qtd_pedidos,
        SAFE_DIVIDE(
            qtd_pedidos,
            SUM(qtd_pedidos) OVER (PARTITION BY store_id)
        ) AS pct_periodo
    FROM pedidos_por_periodo
),

-- Pick the dominant daypart per store, IF any exceeds 45%.
dominantes AS (
    SELECT
        store_id,
        ARRAY_AGG(
            IF(pct_periodo >= 0.45, periodo, NULL)
            IGNORE NULLS
            ORDER BY pct_periodo DESC
            LIMIT 1
        )[SAFE_OFFSET(0)] AS periodo_dominante
    FROM pct_por_periodo
    GROUP BY store_id
)

SELECT
    s.store_id,
    COALESCE(d.periodo_dominante, 'Distribuído') AS label_daypart
FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN dominantes AS d ON s.store_id = d.store_id;
