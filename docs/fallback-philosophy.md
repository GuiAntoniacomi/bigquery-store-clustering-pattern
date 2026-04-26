# Fallback philosophy: "Não Classificado", not "Tier 3"

> A short note on why a new country lands in `Não Classificado` instead of being silently bucketed as "Tier 3 (LatAm)".

## The bug this prevents

The original pipeline (in an earlier version) had this CASE:

```sql
WHEN s.country_code IN ('US', 'GB', 'JP', 'DE') THEN 'Tier 1'
WHEN s.country_code IN ('PT', 'ES', 'IT')      THEN 'Tier 2'
ELSE 'Tier 3 (LatAm)'   -- ← this is the bug
```

A new market — Czech Republic, in the original incident — opened. Stores started coming through the pipeline tagged with `country_code = 'CZ'`. The CASE silently assigned them to `Tier 3 (LatAm)`.

Three weeks later, operations reported: "the new Czech stores are massively outperforming Tier 3 — should we expand?" The answer was: **the Czech stores aren't actually in Tier 3.** They are in a high-PPP market that should have been Tier 1. The "outperformance" was an artifact of comparing them to lower-PPP stores.

The cost wasn't the misranking per se. It was the **strategic decision** that almost got made on the back of bad ranking. Investing in a country because it "outperforms its tier" is exactly the wrong reason to invest.

## The fix

Replace the silent default with a visible fallback:

```sql
WHEN s.country_code IN ('US', 'GB', 'JP', 'DE', ...)  THEN 'Tier 1'
WHEN s.country_code IN ('PT', 'ES', 'IT', ...)        THEN 'Tier 2'
WHEN s.country_code IN ('BR', 'MX', 'CO', ...)        THEN 'Tier 3'
WHEN s.country_code IN ('PH', 'VN', 'ID', ...)        THEN 'Tier 4'
ELSE 'Não Classificado'   -- ← visible
```

Now, the moment a new country flows in, it lands in `Não Classificado`, which:

- Shows up in dashboards as an explicit category, not buried in Tier 3
- Excludes those stores from tier-based NTILE rankings (since `NTILE(5) OVER (PARTITION BY ppp_cluster)` runs separately for each cluster, including the new one)
- Triggers a visible alert in operations review: "stores in cluster `Não Classificado` exist — please classify"

The data team explicitly classifies new countries before they influence rankings.

## Why this is a deeper principle than just one CASE statement

The pattern generalizes:

> **Make missing classifications visible. Never silently default to a populated bucket.**

Examples beyond PPP tier:

- **Channel labels.** New sales channel? `'Outro Canal'`, not `'POS'`.
- **Product categories.** New SKU without category? `'Sem Categoria'`, not `'Bakery'`.
- **Store maturity.** Store with NULL opening_date? `'Sem Data'`, not `'Mature'`.
- **Customer segment.** New customer without enough history? `'Novo'`, not `'Returning'`.

Every fallback that points to a *real* bucket creates a silent classification bug in the making. Fallbacks that point to a *visible "I don't know"* bucket force the conversation that should happen.

## When this principle is wrong

Sometimes a fallback to a real category IS the right answer. Examples:

- **Geographic regions** for established countries — if a country is in `(US, CA)`, defaulting to `'NA'` is fine; the mapping is exhaustive enough.
- **Boolean flags** with explicit FALSE semantics — `is_dev DEFAULT FALSE` is better than `is_dev DEFAULT NULL` because FALSE means "not a dev store" which is the actual semantic.

The rule of thumb: **if the fallback could be a real new case that demands review, fall back to "I don't know". If the fallback is the safe default for the absent value, fall back to the default.**

## How operations consumes "Não Classificado"

The Looker dashboard has a card at the top: "Stores in unclassified PPP cluster: N". When N > 0, the card is amber. When N stays at 0, the card stays neutral.

The dashboard does NOT exclude unclassified stores from the table — it just labels them. Operations sees them, can drill into them, can request the data team to classify them. The visibility is the entire point.

## What if the data team is slow to classify

The unclassified tier becomes its own group in the NTILE ranking. Stores within `Não Classificado` are ranked against each other — the ranking is internally coherent, just not comparable to the named tiers.

Operations is told this in the dashboard description: "Stores in Não Classificado are ranked among themselves. Cross-tier comparison with this group is not meaningful until the data team assigns a tier."

This is the **honest** thing to say. Better than fake comparability.

## The principle one more time

> **Visibility > silent correctness.** Especially when you can't be sure the silent answer is correct.
