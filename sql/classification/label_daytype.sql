-- =============================================================================
-- label_daytype — weekday-vs-weekend behavioral label per store.
--
-- Some stores are weekend-driven (mall locations, leisure districts);
-- others are weekday-driven (business districts, transit hubs); others
-- are balanced. This label captures that, again giving operations a
-- vocabulary for benchmarking.
--
-- DEFINITION:
-- pct_weekend = weekend_orders / total_orders, computed over the 180-day
-- window. Two thresholds at 45% and 35% define the buckets:
-- - >= 45% weekend → Fim de Semana
-- - <  35% weekend → Dia de Semana
-- - between        → Equilibrado
--
-- THRESHOLD NOTE:
-- The 45% upper threshold is conservative. A small number of mall stores
-- in the original dataset land just under 45% (around 44.x%) and end up
-- in 'Equilibrado' — arguably they should be 'Fim de Semana'. The
-- threshold was kept at 45% deliberately to avoid label thrash; lowering
-- to 40% in a future patch is a candidate but requires validation.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.label_daytype` AS

WITH
pedidos_por_tipo_dia AS (
    SELECT
        store_id,
        COUNT(*) AS total_pedidos,
        SUM(IF(dia_semana IN ('Sat', 'Sun'), 1, 0)) AS pedidos_fds
    FROM `my-gcp-project.gold.pedidos_base`
    GROUP BY store_id
),

com_pct AS (
    SELECT
        store_id,
        total_pedidos,
        pedidos_fds,
        SAFE_DIVIDE(pedidos_fds, total_pedidos) AS pct_weekend
    FROM pedidos_por_tipo_dia
)

SELECT
    s.store_id,
    c.pct_weekend,
    CASE
        WHEN c.pct_weekend >= 0.45 THEN 'Fim de Semana'
        WHEN c.pct_weekend < 0.35 THEN 'Dia de Semana'
        WHEN c.pct_weekend IS NULL THEN 'Sem Dados'
        ELSE 'Equilibrado'
    END AS label_daytype
FROM `my-gcp-project.gold.dim_stores` AS s
LEFT JOIN com_pct AS c ON s.store_id = c.store_id;
