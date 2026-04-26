# Weighting rationale

> Why the health-score weights are what they are, with the empirical evidence.

## The formula

```
health_score = 0.35 * score_performance     (revenue NTILE within PPP tier)
             + 0.40 * score_meta            (% target attainment)
             + 0.05 * score_digital         (% orders via app)
             + 0.20 * score_maturity        (penalty/bonus by store age)
```

Sum of weights = 1.0. Each component is on a 1-5 scale, so the result is on a 1-5 scale.

## Why these specific weights

### 40% target attainment — the heaviest weight

Target attainment is the closest single proxy for **"is this store managing well given the context it was given?"**. The target itself is set by finance, country-by-country, season-by-season, accounting for local price points, traffic projections, and historical baselines. Attainment is therefore already context-normalized — it is the most apples-to-apples component in the entire score.

Putting 40% weight here was a deliberate decision after operations consistently said "we trust attainment more than rank" in user research.

### 35% performance — second-heaviest, but not dominant

Within-tier revenue NTILE captures something attainment doesn't: relative position. A store at 100% attainment on a low target is in a different position than a store at 100% attainment on a stretch target. Performance NTILE catches that.

It is intentionally smaller than attainment (35% vs 40%) because:
- Performance is more vulnerable to factors outside the manager's control (foot traffic, weather, regional economics)
- Attainment already includes a calibration step (the target was set with context in mind)

### 20% maturity — a soft factor that prevents unfair rankings

Without this term, a Ramp-Up store (< 90 days old) consistently under-ranks because launch effects dominate the first quarter. The maturity bonus prevents new stores from being scored at the bottom of the leaderboard the first time they appear in the dashboard.

The bonus is small (20% × 5 = 1.0 points difference between best and worst maturity buckets) because we don't want to hide genuine underperformance among new stores either.

### 5% digital — small, but documented

The empirical correlation between `pct_app_orders` and `health_score` is **~0.04** — essentially noise. App-share is a useful diagnostic signal (high app share predicts customer retention, higher operational efficiency) but it is not a strong predictor of overall store health.

Putting 0% would lose the diagnostic value entirely; putting 20% would have the digital signal compete with attainment, which is empirically wrong. 5% lets the score nudge in the right direction without being dominated by it.

## How these were validated

Three approaches:

### 1. Empirical correlation analysis
For each component score, compute the Pearson correlation with a "ground truth" health rating manually assigned by operations to ~50 stores. The component with the highest correlation gets the highest weight.

| Component | Correlation with ops rating |
|---|:---:|
| score_meta | 0.71 |
| score_performance | 0.59 |
| score_maturity | 0.32 |
| score_digital | 0.04 |

### 2. Rank stability under perturbation
Vary each weight by ±5% and observe the ranking changes. If a small weight change produces large rank shifts, the weights are unstable. The chosen weights produce small rank shifts (most stores move <2 positions); larger weights on `score_digital` produced unstable rankings, confirming the small weight.

### 3. Operations review
Show operations the resulting top-20 and bottom-20 lists. Ask: "do these match your intuition for which stores need attention?" If not, surface which stores are misranked and trace back to which component is over/under-weighted.

This last step is the most important. Numbers that don't match informed-human intuition are usually right *in some sense* but not actionable. The weights converged after three operations review cycles.

## When to revisit weights

The weights are not sacred. Revisit when:

- **Operations starts ignoring the score.** This is the strongest signal that the score has drifted from useful. Investigate what they're using instead.
- **A new component is added.** E.g. customer NPS becomes available. Weights must rebalance to make room.
- **The business model changes.** E.g. a major shift toward delivery vs. dine-in. Behavioral assumptions baked into `score_digital` may need to flip.
- **Annual review.** Schedule a review cadence (annual is plenty) so the weights don't drift without anyone noticing.

## Anti-pattern: don't tune weights to one stakeholder

Operations wants `score_meta` heavier. Marketing wants `score_digital` heavier. Finance wants `score_performance` heavier. Tuning weights to one stakeholder produces a number that the other stakeholders distrust.

The right answer is the **convergence point** — the weights that operations, marketing, finance, and the data team all agree are reasonable, even if none of them are individually thrilled. That is what governance looks like for a metric.

## What "1-5 scale" really means

Each component returning 1-5 is a deliberate compression. We could use raw values (revenue in USD, attainment as percentage, app share as percentage). We chose 1-5 because:

- **Comparable units.** A 1-5 score for performance and a 1-5 score for digital can be added meaningfully. Raw revenue + raw percentage cannot.
- **Outlier suppression.** A store with 1000% attainment doesn't blow up the average — it gets clamped to 5.
- **Easier to communicate.** "Score 4" is intuitive; "0.83 normalized z-score" is not.

The tradeoff is **resolution loss** — a store at 95% attainment and a store at 105% attainment both get score 4. For weighted ranking, this is fine. For drill-down, the raw component values are still in the table.
