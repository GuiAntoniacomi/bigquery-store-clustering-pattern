-- =============================================================================
-- store_maturity — lifecycle bucket per store, derived from opening_date.
--
-- WHY THESE THRESHOLDS:
-- - Ramp-Up (< 90 days): the first quarter is dominated by launch effects,
--   sample-size noise, and word-of-mouth growth. Performance scoring is
--   unreliable; rank these stores conservatively.
-- - Young (90 - 365 days): early year. Operational kinks are still being
--   ironed out; targets ramp gradually. Score with reduced weight.
-- - Mature (1 - 2 years): steady-state operation. Performance is a fair
--   reflection of management quality.
-- - Established (2+ years): the operation is proven. Trends matter more
--   than levels.
--
-- These thresholds are conservative. The original system used 90 / 365 / 730
-- and they survived 4 review cycles before anyone proposed changing them.
-- =============================================================================

CREATE OR REPLACE VIEW `my-gcp-project.gold.store_maturity` AS

SELECT
    s.store_id,
    s.opening_date,
    DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) AS store_age_days,

    CASE
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 90 THEN 'Ramp-Up'
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 365 THEN 'Young'
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 730 THEN 'Mature'
        ELSE 'Established'
    END AS store_maturity,

    -- Maturity bonus/penalty: scored 1-5 to fit the weighted health score.
    -- Ramp-Up gets a neutral 3 (don't punish for being new).
    -- Young gets 4 (proven launch, room to grow).
    -- Mature gets 5 (peak rankability).
    -- Established gets 4 (peak passed; growth is harder to extract).
    CASE
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 90 THEN 3
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 365 THEN 4
        WHEN DATE_DIFF(CURRENT_DATE(), s.opening_date, DAY) < 730 THEN 5
        ELSE 4
    END AS score_maturity

FROM `my-gcp-project.gold.dim_stores` AS s;
