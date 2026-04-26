-- =============================================================================
-- ppp_cluster — Purchasing-Power-Parity tier per store.
--
-- WHY THIS EXISTS:
-- Comparing revenue across countries with different costs of living is a
-- category mistake. A store earning $10/transaction in Manhattan and a
-- store earning $4/transaction in Bangkok are not in different leagues —
-- they are in different ECONOMIES. Bucket them by PPP, then rank within
-- bucket.
--
-- Tier definitions are based on World Bank PPP-adjusted GDP per capita
-- bands. The mapping is curated, not algorithmic — it changes ~once a year
-- and is reviewed by the data team + finance.
--
-- FALLBACK PHILOSOPHY:
-- New countries land in 'Não Classificado', NOT in 'Tier 3'. Silent
-- mis-bucketing is the worst kind of bug; visible-as-unclassified is safe.
-- See docs/fallback-philosophy.md.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.ppp_cluster` AS

SELECT
    s.store_id,
    s.country_code,

    CASE
        -- Tier 1: high-PPP markets (~$50k+ GDP-per-capita PPP).
        WHEN s.country_code IN ('US', 'GB', 'DE', 'FR', 'JP', 'SG', 'CZ', 'KR')
            THEN 'Tier 1'

        -- Tier 2: upper-middle PPP markets.
        WHEN s.country_code IN ('PT', 'ES', 'IT', 'CL', 'AR')
            THEN 'Tier 2'

        -- Tier 3: middle PPP markets.
        WHEN s.country_code IN ('BR', 'MX', 'CO', 'PE', 'TH', 'MY')
            THEN 'Tier 3'

        -- Tier 4: lower PPP markets.
        WHEN s.country_code IN ('PH', 'VN', 'ID', 'KZ', 'RS')
            THEN 'Tier 4'

        -- Anything else: unclassified. Visible to the data team for
        -- explicit review before it influences any ranking.
        ELSE 'Não Classificado'
    END AS ppp_cluster

FROM `my-gcp-project.gold.dim_stores` AS s;
