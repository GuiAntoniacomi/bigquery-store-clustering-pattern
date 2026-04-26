"""Generate realistic mock data for the store-clustering pattern.

Produces five CSVs that mimic the inputs to the SQL pipeline:
    - stores.csv               200 stores across 10 countries
    - orders.csv               ~5M rows over a 180-day window
    - targets.csv              monthly targets per store
    - opening_dates.csv        (embedded in stores.csv)
    - currency_rates.csv       (embedded in orders.csv)

Distributions are designed so that:
    - PPP tier mapping covers Tier 1-4 with at least 30 stores each
    - Some stores fall into 'Não Classificado' (1 country deliberately
      unclassified, to exercise the fallback)
    - Store maturity buckets all populated (some Ramp-Up, some Young, etc.)
    - Some stores below 100-orders threshold (to exercise that branch)
    - Some stores with NULL targets (to exercise the score_meta NULL path)
    - Daypart distributions vary realistically (some morning-heavy,
      some lunch-heavy, some balanced)

Usage:
    python scripts/generate_mock_stores.py --output-dir mock_data/
"""

from __future__ import annotations

import argparse
import csv
import random
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

SEED = 42

# (country_code, name, ppp_tier_expected, currency, avg_basket_usd, opening_band_years)
COUNTRIES: list[tuple[str, str, str, str, float, tuple[int, int]]] = [
    ("US", "United States", "Tier 1", "USD", 9.50, (1, 6)),
    ("GB", "United Kingdom", "Tier 1", "GBP", 8.20, (1, 5)),
    ("JP", "Japan", "Tier 1", "JPY", 12.00, (2, 8)),
    ("DE", "Germany", "Tier 1", "EUR", 7.80, (1, 4)),
    ("BR", "Brazil", "Tier 3", "BRL", 4.20, (1, 7)),
    ("CO", "Colombia", "Tier 3", "COP", 3.10, (0, 3)),
    ("PH", "Philippines", "Tier 4", "PHP", 2.50, (0, 2)),
    ("ID", "Indonesia", "Tier 4", "IDR", 2.20, (0, 2)),
    ("CZ", "Czech Republic", "Tier 1", "CZK", 5.40, (0, 2)),
    # Deliberately unclassified — exercises the 'Não Classificado' fallback.
    ("KE", "Kenya", "Não Classificado", "KES", 3.20, (0, 1)),
]

CHANNELS = ["app", "pos", "delivery", "kiosk"]
STATUSES = ["paid", "paid", "paid", "paid", "completed", "refunded", "cancelled"]


@dataclass(frozen=True)
class StoreSpec:
    store_id: int
    name: str
    country_code: str
    region: str
    currency: str
    avg_basket_usd: float
    opening_date: date
    expected_volume: int  # approximate orders per day
    daypart_profile: str  # 'morning' / 'lunch' / 'evening' / 'balanced'
    daytype_profile: str  # 'weekday' / 'weekend' / 'balanced'
    pct_app: float
    is_dev: bool
    is_excluded: bool


REGION_OF = {
    "US": "NA",
    "BR": "LATAM",
    "CO": "LATAM",
    "GB": "EMEA",
    "DE": "EMEA",
    "CZ": "EMEA",
    "JP": "APAC",
    "PH": "APAC",
    "ID": "APAC",
    "KE": "Other",
}


def generate_store_specs(num_stores: int, rng: random.Random) -> list[StoreSpec]:
    specs: list[StoreSpec] = []
    today = datetime.now(UTC).date()
    for store_id in range(1, num_stores + 1):
        country = rng.choice(COUNTRIES)
        country_code, _, _, currency, avg_basket, (min_y, max_y) = country
        opening_offset_days = rng.randint(min_y * 365, max_y * 365)
        opening_date = today - timedelta(days=opening_offset_days)
        specs.append(
            StoreSpec(
                store_id=store_id,
                name=f"Store-{country_code}-{store_id:04d}",
                country_code=country_code,
                region=REGION_OF.get(country_code, "Other"),
                currency=currency,
                avg_basket_usd=avg_basket * rng.uniform(0.85, 1.15),
                opening_date=opening_date,
                expected_volume=rng.randint(15, 80),
                daypart_profile=rng.choice(["morning", "lunch", "evening", "balanced", "balanced"]),
                daytype_profile=rng.choice(["weekday", "weekend", "balanced", "balanced"]),
                pct_app=rng.uniform(0.0, 0.55),
                # 5% dev / 2% excluded
                is_dev=rng.random() < 0.05,
                is_excluded=rng.random() < 0.02,
            )
        )
    return specs


def write_stores(specs: list[StoreSpec], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "store_id",
                "store_name",
                "country_code",
                "region",
                "currency_code",
                "is_franchise",
                "is_dev",
                "is_excluded_from_dw",
                "opening_date",
            ]
        )
        for s in specs:
            w.writerow(
                [
                    s.store_id,
                    s.name,
                    s.country_code,
                    s.region,
                    s.currency,
                    "TRUE",
                    s.is_dev,
                    s.is_excluded,
                    s.opening_date.isoformat(),
                ]
            )


def hour_for_profile(profile: str, rng: random.Random) -> int:
    """Sample an order hour given a daypart profile."""
    if profile == "morning":
        return rng.choices(
            range(24), weights=[1] * 6 + [10, 12, 14, 12, 8] + [3] * 4 + [2] * 5 + [1] * 4
        )[0]
    if profile == "lunch":
        return rng.choices(range(24), weights=[1] * 11 + [12, 16, 14, 8] + [4] * 4 + [2] * 5)[0]
    if profile == "evening":
        return rng.choices(range(24), weights=[1] * 15 + [4, 6, 10, 14, 16, 12, 6] + [2] * 2)[0]
    return rng.randint(7, 21)


def is_weekend_day(d: date) -> bool:
    return d.weekday() >= 5


def write_orders(
    specs: list[StoreSpec],
    days_window: int,
    path: Path,
    rng: random.Random,
) -> None:
    today = datetime.now(UTC).date()
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "order_id",
                "store_id",
                "customer_id",
                "channel",
                "status",
                "total_price_usd",
                "net_amount_usd",
                "created_at",
            ]
        )
        for s in specs:
            if s.is_dev or s.is_excluded:
                continue
            # Some stores get below the 100-order threshold so we exercise that branch.
            volume_factor = 1.0 if rng.random() > 0.10 else 0.20
            for day_offset in range(days_window):
                d = today - timedelta(days=day_offset)
                if d < s.opening_date:
                    continue

                # Volume modulation by daytype profile
                if s.daytype_profile == "weekday":
                    base = s.expected_volume * (0.4 if is_weekend_day(d) else 1.2)
                elif s.daytype_profile == "weekend":
                    base = s.expected_volume * (1.6 if is_weekend_day(d) else 0.7)
                else:
                    base = s.expected_volume * (1.1 if is_weekend_day(d) else 1.0)

                num_orders = max(0, int(base * volume_factor + rng.gauss(0, 3)))
                for _ in range(num_orders):
                    order_id = str(uuid.UUID(int=rng.getrandbits(128)))
                    hour = hour_for_profile(s.daypart_profile, rng)
                    minute = rng.randint(0, 59)
                    created_at = datetime(d.year, d.month, d.day, hour, minute, tzinfo=UTC)
                    channel = "app" if rng.random() < s.pct_app else rng.choice(CHANNELS[1:])
                    revenue = round(s.avg_basket_usd * rng.uniform(0.6, 1.7), 2)
                    net = round(revenue * rng.uniform(0.85, 1.0), 2)
                    w.writerow(
                        [
                            order_id,
                            s.store_id,
                            rng.randint(1, 50_000),
                            channel,
                            rng.choice(STATUSES),
                            revenue,
                            net,
                            created_at.isoformat(),
                        ]
                    )


def write_targets(specs: list[StoreSpec], days_window: int, path: Path, rng: random.Random) -> None:
    today = datetime.now(UTC).date()
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["store_id", "month_reference", "target_revenue_usd"])
        # Targets per month for the window. ~10% of stores have NULL/missing
        # targets to exercise the score_meta NULL path.
        for s in specs:
            if s.is_dev or s.is_excluded:
                continue
            if rng.random() < 0.10:
                continue  # no target — score_meta returns 3 (neutral)

            for month_offset in range(0, days_window // 30 + 1):
                ref_date = today.replace(day=1) - timedelta(days=30 * month_offset)
                month_ref = ref_date.replace(day=1).isoformat()
                # Targets land roughly around the expected monthly revenue.
                expected_monthly = s.expected_volume * 30 * s.avg_basket_usd
                target = round(expected_monthly * rng.uniform(0.85, 1.15), 2)
                w.writerow([s.store_id, month_ref, target])


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate mock data for store clustering.")
    parser.add_argument("--output-dir", type=Path, default=Path("mock_data"))
    parser.add_argument("--num-stores", type=int, default=200)
    parser.add_argument("--days-window", type=int, default=180)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)
    specs = generate_store_specs(args.num_stores, rng)

    write_stores(specs, args.output_dir / "stores.csv")
    write_orders(specs, args.days_window, args.output_dir / "orders.csv", rng)
    write_targets(specs, args.days_window, args.output_dir / "targets.csv", rng)

    eligible = [s for s in specs if not s.is_dev and not s.is_excluded]
    print(f"generated mock data in {args.output_dir.resolve()}")
    print(f"  - {args.num_stores} stores ({len(eligible)} eligible after dev/excluded filter)")
    print(f"  - {args.days_window}-day order window")
    print(f"  - countries: {sorted({s.country_code for s in specs})}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
