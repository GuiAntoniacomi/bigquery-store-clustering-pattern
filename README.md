# bigquery-store-clustering-pattern

> Pattern repository for ranking and clustering retail stores **across countries with different currencies, costs of living, and operational maturity**, without producing the misleading "global average" that punishes stores for context they didn't choose.

This repo demonstrates the architectural pattern behind a real production health-score model for an international franchise network (under NDA): a weighted score combining performance, target attainment, digital adoption and maturity; behavioral labels (day-part, day-type, store-age bucket); and a PPP-based country tier that turns "store A vs. store B" into a question worth asking.

The volumes, country list, and weights are sanitized. The mechanics — weighted scoring, NTILE-based ranking, PPP normalization, `Não Classificado` fallback — are faithful to the real system.

---

## The problem this solves

> "Why is store ABC ranked above store XYZ when ABC's revenue is half of XYZ's?"
>
> — every operations director, looking at every "global ranking" dashboard, ever

Comparing retail stores across a multi-country footprint with a global-average ranking is **wrong by construction**. A store in São Paulo selling R$50k/month and a store in London selling £50k/month are not in the same race. Currency is the obvious gap — purchasing-power parity, opening-month maturity, weekend-vs-weekday traffic mix, and digital adoption are the less obvious ones.

This repo's pattern fixes that with five moves:

1. **Normalize the comparison frame.** Stores are bucketed into PPP tiers (Tier 1–4) so ranking is intra-tier, not global.
2. **Score on multiple dimensions.** Performance, target attainment, digital adoption, and maturity each contribute to a weighted health score. Documented weights, documented rationale.
3. **NTILE-rank within tier.** A store's rank reflects its position *among comparable stores*, not against a São Paulo-vs-Tokyo apples-to-oranges baseline.
4. **Surface behavioral segmentation.** `store_maturity`, `label_daypart`, `label_daytype` give operations a vocabulary for "stores like this one" that's richer than country flags.
5. **Fall back to "Não Classificado", not to "Tier 3".** New markets are visible-as-new, not silently mis-bucketed.

The output is a single Looker-ready table where every store has a health score, a tier, a maturity bucket, and behavioral labels — comparable, ranked, sliceable.

---

## Architecture

```mermaid
flowchart TB
    subgraph SOURCES["Source facts"]
        F1[fct_orders<br/>180-day window]
        F2[fct_targets<br/>monthly goals]
        F3[dim_stores<br/>opening_date, country]
    end

    subgraph BASE["Base CTE — read once, use everywhere"]
        B1[pedidos_base<br/>1 read of fct_orders]
    end

    subgraph SCORING["Scoring layer (1–5 scale each)"]
        S1[score_performance<br/>NTILE within tier]
        S2[score_meta<br/>achievement vs target]
        S3[score_digital<br/>% app orders]
    end

    subgraph CLASSIFICATION["Behavioral labels"]
        C1[store_maturity]
        C2[label_daypart]
        C3[label_daytype]
        C4[ppp_cluster]
    end

    subgraph FINAL["Final clustering table"]
        FN[ds_gold.store_clusters<br/>health_score + labels]
    end

    F1 --> B1
    F2 --> S2
    F3 --> C1
    F3 --> C4
    B1 --> S1
    B1 --> S3
    B1 --> C2
    B1 --> C3
    S1 --> FN
    S2 --> FN
    S3 --> FN
    C1 --> FN
    C2 --> FN
    C3 --> FN
    C4 --> FN

    style SOURCES fill:#1E2530,stroke:#5A6070,color:#ECE9E0
    style BASE fill:#11151C,stroke:#7DD3A3,color:#ECE9E0
    style SCORING fill:#11151C,stroke:#E8B468,color:#ECE9E0
    style CLASSIFICATION fill:#11151C,stroke:#E8B468,color:#ECE9E0
    style FINAL fill:#161B23,stroke:#E8B468,color:#ECE9E0
```

The `pedidos_base` CTE is the **single read** of `fct_orders` — every downstream score that needs order-level data reads from this CTE, not from the raw fact. In the original pipeline, this single optimization cut the query from 5 reads of a 180-day window to 1, dropping the cost of a full clustering run by ~70%.

---

## Health score — the formula

```
health_score = 0.35 × score_performance     (revenue NTILE within PPP tier)
             + 0.40 × score_meta            (% target attainment, capped at 100%)
             + 0.05 × score_digital         (% orders via app)
             + 0.20 × score_maturity        (penalty/bonus for ramp-up vs mature)
```

Each component is on a **1–5 scale** (NTILE-5). The score itself is therefore on a 1–5 scale. Stores below 2.0 are flagged for operations review; stores above 4.0 are studied for replication.

The 5% weight on `score_digital` is intentionally low and was validated empirically — see [`docs/weighting-rationale.md`](docs/weighting-rationale.md).

---

## Behavioral labels

Every store gets four labels that operations teams can filter on:

| Label | Values | Meaning |
|---|---|---|
| `store_maturity` | Ramp-Up / Young / Mature / Established | Lifecycle phase by store age |
| `label_daypart` | Manhã / Almoço / Tarde / Distribuído | Time-of-day where most volume happens |
| `label_daytype` | Fim de Semana / Dia de Semana / Equilibrado | Weekday-vs-weekend volume profile |
| `ppp_cluster` | Tier 1 / Tier 2 / Tier 3 / Tier 4 / Não Classificado | Purchasing-power-parity bucket |

The combination — for example `(Mature, Almoço, Dia de Semana, Tier 1)` — gives operations a vocabulary for "stores like this one" that's actionable. A new manager hired into a Tier 2 ramp-up weekend-driven lunch store can be benchmarked against four other stores in the same combination, not against a global average.

---

## What's in this repo (and what's not)

**In:**
- Full SQL pipeline, organized by concern (`base/` → `scoring/` → `classification/` → `final/`)
- A Python mock generator that produces 200 stores across 10 countries with realistic distributions
- Five docs covering the multi-country challenge, the weighting rationale, the fallback philosophy, score-stability caveats, and the architecture
- Tests that run the full SQL pipeline against the mock data using DuckDB (no GCP required)
- CI that lints SQL with sqlfluff and runs the test suite

**Not in:**
- Production credentials or real GCP project IDs
- The original company's exact weights or threshold values (the principles transfer; the numbers are illustrative)
- The Looker dashboard that consumes this table (lives in [`lookml-fanout-symmetric-aggregates`](https://github.com/guilhermeantoniacomi/lookml-fanout-symmetric-aggregates) territory)

---

## Quick start

```bash
git clone https://github.com/guilhermeantoniacomi/bigquery-store-clustering-pattern.git
cd bigquery-store-clustering-pattern

# Generate mock data
python scripts/generate_mock_stores.py --output-dir mock_data/

# Run the full SQL pipeline against DuckDB
pytest tests/ -v
# Asserts: every store has a health_score, every store has a ppp_cluster,
# the inflation tier distribution matches the country list.

# Or, paste the SQL into a BigQuery sandbox (after loading the mock CSVs):
bq load --source_format=CSV --autodetect raw.stores mock_data/stores.csv
bq query --use_legacy_sql=false < sql/final/store_clusters.sql
```

---

## Key decisions (and the alternatives rejected)

### NTILE within PPP tier vs. global NTILE
**Why:** global NTILE punishes Tier 4 stores for being in Tier 4 — they always rank in the bottom quintile. NTILE within tier asks "how is this store doing *relative to comparable stores*?" — which is the question operations is actually asking.

### Weighted score vs. K-Means clustering
**Why:** the team needs to **explain the score to a non-data audience**. A K-Means cluster is a label nobody can defend in a meeting. A weighted score with documented weights is auditable and renegotiable. K-Means was tried (`v0.x`); the weights model replaced it because operations could finally trust the number.

### "Não Classificado" fallback vs. "Tier 3 (LatAm)" default
**Why:** silent mis-bucketing is the worst kind of bug. A new market entering the system as Tier 3 produces a wrong ranking immediately. As `Não Classificado`, it is visible to the data team for explicit classification before it influences any decision.
See: [`docs/fallback-philosophy.md`](docs/fallback-philosophy.md)

### 35% / 40% / 5% / 20% weights
**Why:** validated empirically against historical operations decisions. Each weight is documented with the reasoning, including the empirical correlation that motivated `score_digital` at only 5%.
See: [`docs/weighting-rationale.md`](docs/weighting-rationale.md)

---

## Folder layout

```
bigquery-store-clustering-pattern/
├── sql/
│   ├── base/                   # one read of fct_orders, reused by everything downstream
│   ├── scoring/                # weighted score components, each on 1–5 scale
│   ├── classification/         # behavioral labels (maturity, daypart, daytype, ppp)
│   └── final/                  # store_clusters table assembly
├── scripts/
│   └── generate_mock_stores.py # 200 stores, 10 countries, realistic distributions
├── docs/
│   ├── multi-country-challenge.md
│   ├── weighting-rationale.md
│   ├── fallback-philosophy.md
│   ├── score-stability-notes.md
│   └── architecture.md
├── tests/
│   └── test_pipeline_end_to_end.py
└── .github/workflows/
    ├── sql-lint.yml
    └── python-lint.yml
```

---

## License

MIT — see [`LICENSE`](LICENSE).

---

## Author

**Guilherme Antoniacomi** — Senior Data Analyst & Analytics Engineer
[Portfolio](https://guilhermeantoniacomi.github.io) · [LinkedIn](https://bit.ly/portfolioguilhermeantoniacomi) · [Email](mailto:antoniacomi.gs@gmail.com)
