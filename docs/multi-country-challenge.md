# The multi-country challenge

> Why a global store ranking is wrong, what to do instead, and how the PPP-tier approach in this repo solves the problem.

## The naïve question

"Which stores are doing best?"

The naïve answer is: rank all stores by revenue, take the top 10. Done.

This is wrong on a multi-country footprint. Here is a real example, anonymized:

| Store | Country | Revenue (USD) | "Global rank" |
|---|---|---:|:---:|
| Store-NY-001 | United States | $84,000 | **1** |
| Store-LON-003 | UK | $62,000 | 2 |
| Store-TKY-007 | Japan | $51,000 | 3 |
| Store-SP-012 | Brazil | $18,000 | 47 |
| Store-BKK-002 | Thailand | $11,000 | 92 |

The Bangkok store at rank 92 might be the **best-managed store in the entire fleet** — best target attainment, best customer retention, best NPS. The global ranking will never tell you that, because it asks the wrong question.

## What "wrong question" means here

Revenue in USD compares purchasing-power across markets. A $11k month in Thailand and a $84k month in Manhattan might represent **identical local-market performance** — they are different sizes only because the costs of living, the price points, the customer wallet sizes are different.

A global ranking conflates "context the store was placed in" with "decisions the store manager made." Operations cannot act on the first; they hire to improve the second. The ranking has to separate them.

## The fix in this repo

Three moves, working together:

### 1. Bucket stores by PPP tier
Group countries into 4 bands by GDP-per-capita PPP. Now every comparison happens within a tier — Manhattan vs. London vs. Tokyo (Tier 1), Bangkok vs. Mumbai vs. Manila (Tier 4).

### 2. Rank within tier (NTILE)
Use `NTILE(5) OVER (PARTITION BY ppp_cluster ORDER BY revenue DESC)` to score each store 1-5 against its tier-mates. The Bangkok store now competes with stores it actually shares context with.

### 3. Combine ranking with target attainment
Even within a tier, raw revenue doesn't capture management quality. A Tier 4 store with weak revenue but 110% target attainment is doing more with less than a Tier 1 store with strong revenue but 90% attainment. The weighted score (`health_score = 0.35 * performance + 0.40 * attainment + ...`) makes that explicit.

## What changes after the fix

The Bangkok store from above might land here:

| Store | Country | PPP Tier | Tier rank | Attainment | Health score | Health bucket |
|---|---|---|:---:|:---:|:---:|---|
| Store-BKK-002 | Thailand | Tier 4 | **1** of 8 | 112% | 4.6 | **Excellent** |

It went from "rank 92 globally" (a number nobody acts on) to "rank 1 in its tier with 112% attainment" (a number that triggers a "what is this store doing right that we should replicate?" conversation).

## What this is NOT

This is **not** a way to give every store a participation trophy. The bottom NTILE within Tier 1 still gets score 1; the bottom NTILE within Tier 4 still gets score 1. Underperformance is still flagged.

The fix is about **comparability**, not about hiding bad performance. Bad performance is a real thing; bad comparison is the bug.

## Why PPP and not raw GDP

Raw GDP per capita conflates wages with cost of living. Two countries can have the same GDP per capita but very different consumer wallet sizes for premium retail. PPP normalizes this — it asks "what does the same basket of goods cost?" across countries, which is closer to "how much can a customer spend on coffee/retail/etc here?"

PPP isn't perfect either (it averages across categories, not across the specific category you operate in), but it is a substantial improvement over raw revenue or raw GDP.

## When PPP itself is wrong

PPP fails for highly stratified markets. A Tier 3 country with extreme income inequality might have a small premium-retail customer base that behaves like a Tier 1 segment. In that case, the store's tier should reflect its **catchment area**, not the country average.

The original system handles this with manual override: certain stores in Tier 3 countries are pinned to Tier 2 because they are in premium catchment areas. The override is documented per-store with rationale, and reviewed annually.

This is a real-world pragmatic compromise. There is no clean automated way to handle catchment-area heterogeneity. Document the overrides and move on.

## The deeper principle

> **Comparability is a property of the question, not the data.**

The same store can be "ranked 92" or "ranked 1" depending on what cohort you compare it to. The data hasn't changed. The cohort has. Choosing the right cohort is a modeling decision — and like every modeling decision, it should be explicit, defensible, and reviewable.
