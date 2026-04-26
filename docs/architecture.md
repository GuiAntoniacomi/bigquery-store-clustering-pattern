# Architecture

## Pipeline structure

```
sql/
├── base/                   # one read of fct_orders, used everywhere
│   └── pedidos_base.sql
├── scoring/                # 1-5 scores, weighted into health_score
│   ├── score_performance.sql      ← NTILE within PPP tier
│   ├── score_meta.sql             ← target attainment buckets
│   ├── score_digital.sql          ← app-share buckets
│   └── health_score.sql           ← weighted combination
├── classification/         # behavioral labels (no scoring)
│   ├── store_maturity.sql         ← Ramp-Up / Young / Mature / Established
│   ├── label_daypart.sql          ← Manhã / Almoço / Tarde / Distribuído
│   ├── label_daytype.sql          ← FDS / Dia útil / Equilibrado
│   └── ppp_cluster.sql            ← Tier 1-4 / Não Classificado
└── final/
    └── store_clusters.sql         ← assembled output
```

Order of execution:

1. `pedidos_base` (one materialized table — runs first)
2. `ppp_cluster`, `store_maturity` (independent, run in parallel)
3. `score_performance`, `score_meta`, `score_digital` (read pedidos_base + classifications)
4. `label_daypart`, `label_daytype` (read pedidos_base)
5. `health_score` (reads all scores)
6. `store_clusters` (reads everything, assembles final table)

## DAG

```mermaid
flowchart TB
    PED[pedidos_base<br/><i>materialized table</i>]

    PPP[ppp_cluster<br/><i>view</i>]
    MAT[store_maturity<br/><i>view</i>]

    SP[score_performance]
    SM[score_meta]
    SD[score_digital]
    DP[label_daypart]
    DT[label_daytype]

    HS[health_score]

    SC[store_clusters<br/><i>final table</i>]

    PED --> SP
    PED --> SD
    PED --> DP
    PED --> DT
    PPP --> SP

    MAT --> HS
    SP --> HS
    SM --> HS
    SD --> HS

    HS --> SC
    PPP --> SC
    MAT --> SC
    DP --> SC
    DT --> SC
```

## Materialization decisions

| File | Materialization | Why |
|---|---|---|
| `pedidos_base` | Materialized table (partitioned + clustered) | Read by 5+ downstream queries; full materialize is cheaper than 5 reads |
| `ppp_cluster`, `store_maturity` | View | Cheap CASE expressions; no benefit to materializing |
| `score_*` | View | Read once by `health_score`; materialize would be wasted |
| `label_*` | View | Same as scores |
| `health_score` | View | Read once by `store_clusters` |
| `store_clusters` | Materialized table (clustered) | The Looker dashboard reads this directly; needs to be fast |

The principle: materialize what's read multiple times; view what's read once.

## Scheduling

In production, the pipeline runs once per day at ~03:00 UTC, after the upstream `fct_orders` refresh. Tags applied:

- `pedidos_base` → `tag: store_clusters_base`
- All scoring + classification + health → `tag: store_clusters_intermediate`
- `store_clusters` → `tag: store_clusters_final`

The Dataform workflow runs them in tag order. Failures in one tier don't cascade to the next — if `score_meta` fails, the rest of the scores still compute and `store_clusters` reports "score_meta missing for the following stores: ..." in a sanity check.

## Cost characteristics

For ~200 stores, 180 days of orders, ~5M order rows:

- `pedidos_base` materialization: ~3 GB scanned, ~$0.015 per refresh
- All views: ~0.5 GB total scanned, ~$0.003 per refresh
- `store_clusters` materialization: ~0.1 GB scanned, ~$0.0005 per refresh

Total daily cost: ~$0.02. Annualized: ~$7. The `pedidos_base` consolidation matters more for query *speed* (8 minutes → 30 seconds) than for cost — though the cost win is real too.

## Why this DAG and not flat

Earlier versions had every score read directly from `fct_orders` (5 reads of the same data). Consolidating into `pedidos_base` was the single biggest performance and cost improvement.

The downside: one extra layer to maintain. The CTE has its own filter, its own column rename, its own pre-computed time-of-day extraction. When operations needs a new derived column (e.g. `is_holiday`), it goes into `pedidos_base` and propagates downstream automatically.

In practice, this DAG has been stable for 6+ months without structural changes. Components evolved (weights changed, thresholds tuned) but the topology held.
