# Score stability notes

> Caveats and known instabilities of the health score, in plain text. Read this before defending a ranking against operations.

## What the score is and is not

The health score is a **continuous 1-5 number** combining four components. It is:

- **Deterministic** for a given snapshot of the inputs. Re-running the pipeline against the same data produces the same scores.
- **Comparable** within a PPP tier. Across tiers, comparisons are not meaningful — see [`docs/multi-country-challenge.md`](multi-country-challenge.md).
- **Sensitive** to the input window (180 days). Different windows produce different scores.

It is **not** a ranking. The score is an input to ranking; ranking comes from `NTILE(5)` on the score within tier.

## Known instabilities

### 1. Tier 2 and Tier 4 with limited target data

Some markets have only ~1 month of `fct_targets` history. For these markets:

- `score_meta` is computed but with low statistical power
- One bad month can drag the average attainment down significantly
- Stores in these tiers tend to land at extreme scores (very high or very low) more often than Tier 1 / Tier 3

**Operational mitigation:** the dashboard shows the underlying `pct_atingimento` next to `score_meta` so operations can see when the score is based on thin data. Don't trust extreme `score_meta` values from Tier 2 / Tier 4 without checking sample size first.

### 2. Stores under 100 orders / 180 days

Stores below the volume threshold get **score 3 (neutral)** for `score_performance`. This is a deliberate compromise:

- We can't NTILE-rank them fairly (sample size too small)
- We can't exclude them entirely (operations needs visibility)
- Score 3 is the "we don't know" position

The side effect: a low-volume store with low attainment gets `health_score ≈ 2.7`, which lands in `Watch` not `At Risk`. A truly underperforming low-volume store can hide here. Combine with the `total_pedidos` filter in the dashboard to catch them.

### 3. The 45% / 35% thresholds in `label_daytype`

Stores with `pct_weekend` near 45% (e.g. 44.6%) land in `Equilibrado`, not `Fim de Semana`. The threshold is conservative. A future patch could lower it to 40% to catch borderline mall stores — but this would shift many stores' labels and require a coordinated communication with operations to avoid confusion.

In the original system, a known case is **Shopping Dom Pedro** at `pct_weekend = 46.4%`. Just above 45%, so labeled `Fim de Semana` correctly. Other mall stores at 43-44% are mislabeled `Equilibrado` — the threshold is the issue.

### 4. The 90 / 365 / 730 day cutoffs in `store_maturity`

These are conservative and round. Real ramp-up curves vary by market and concept — some stores are "mature" at 6 months, others take 18. The thresholds capture the median, not every store.

The score impact is bounded (`score_maturity` is on a 1-5 scale, weighted at 20%) so the worst-case mislabel costs ~0.2 health-score points. Acceptable for now.

## What invalidates a score

Don't show or act on a health score when:

- **Source pipeline failed.** If `fct_orders` didn't refresh, the score is stale. The `computed_at` column in `store_clusters` lets you check.
- **A new country just landed in `Não Classificado`.** Until the data team classifies, ranking is internal-only.
- **A store opened within the last 30 days.** Even with maturity bonus, sample size is too small for meaningful scoring. Hide these or annotate with "new — score not yet meaningful."

## What ABOUT the score is invalidated by all of this

Not the score itself — the score is computed correctly, deterministically, every day.

What can be invalidated is the **interpretation**. "Store X has health score 2.4 → action needed" is wrong if X has 50 orders in the window or just opened or sits in `Não Classificado`. The score is mechanically correct; the conclusion drawn from it is what fails.

Document the limits. Surface them in the dashboard. Don't pretend the number means more than it does.

## When to refactor vs. when to live with it

The instabilities above are documented and bounded. Refactoring should happen when:

- A new component (e.g. NPS) becomes available and existing weights stop being defensible
- A threshold mislabels >5% of stores in operations review
- A new market joins that the current tier mapping can't accommodate

Don't refactor for:

- "I don't like store X being scored 3.2" — that's a request to tune the model to one stakeholder's intuition. See [`docs/weighting-rationale.md`](weighting-rationale.md).
- "I want a 1-10 scale instead of 1-5" — cosmetic, doesn't change anything substantive.
- "Can we add a fifth component?" — needs to be earned. Show empirical correlation > 0.3 with operations rating, or leave it alone.

## The one rule

> **Numbers without context are weapons.** The score is correct; what it means in any specific case is a judgment call.

Surface the context (sample size, tier, maturity, last refresh) next to the score. Train operations to read both. Resist the urge to "improve" the score by tuning weights when the issue is interpretation, not computation.
