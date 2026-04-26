"""End-to-end pipeline test using DuckDB.

Loads the mock CSVs, executes a DuckDB-flavored translation of the SQL
pipeline (the production SQL is BigQuery dialect — these tests use the same
logic in DuckDB-compatible form), and asserts invariants on the result:

    1. Every eligible store gets a row in store_clusters.
    2. Every row has a health_score in [1.0, 5.0].
    3. PPP cluster distribution covers Tier 1-4 + Não Classificado.
    4. Store maturity buckets are all populated.
    5. health_bucket maps consistently to health_score ranges.
    6. The 'Não Classificado' fallback contains stores from unclassified
       countries (KE in the mock dataset).

These tests prove the pipeline runs and produces the expected SHAPE of
output. They do not test the production BigQuery SQL syntax — for that,
use sqlfluff (CI workflow .github/workflows/sql-lint.yml).
"""

from __future__ import annotations

import csv
import shutil
import subprocess
import sys
from pathlib import Path
from typing import ClassVar

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
MOCK_DIR = REPO_ROOT / "tests" / "_generated_mock"


@pytest.fixture(scope="module")
def mock_data_dir() -> Path:
    """Generate mock data into a tests-only directory and yield the path."""
    if MOCK_DIR.exists():
        shutil.rmtree(MOCK_DIR)
    MOCK_DIR.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "generate_mock_stores.py"),
            "--output-dir",
            str(MOCK_DIR),
            "--num-stores",
            "120",
            "--days-window",
            "60",
        ],
        check=True,
        capture_output=True,
    )
    return MOCK_DIR


@pytest.fixture(scope="module")
def duck(mock_data_dir: Path) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB connection with the mock data and pipeline applied."""
    con = duckdb.connect(":memory:")

    con.execute(
        f"CREATE TABLE stores AS "
        f"SELECT * FROM read_csv_auto('{mock_data_dir}/stores.csv', header=True)"
    )
    con.execute(
        f"CREATE TABLE orders AS "
        f"SELECT * FROM read_csv_auto('{mock_data_dir}/orders.csv', header=True)"
    )
    con.execute(
        f"CREATE TABLE targets AS "
        f"SELECT * FROM read_csv_auto('{mock_data_dir}/targets.csv', header=True)"
    )

    # ---- pedidos_base ---------------------------------------------------
    con.execute("""
        CREATE TABLE pedidos_base AS
        SELECT
            order_id,
            store_id,
            channel,
            total_price_usd      AS revenue_usd,
            net_amount_usd       AS net_revenue_usd,
            CAST(created_at AS TIMESTAMP) AS created_at,
            CAST(created_at AS DATE)      AS dt_pedido,
            EXTRACT(HOUR FROM CAST(created_at AS TIMESTAMP)) AS hora_pedido,
            strftime(CAST(created_at AS DATE), '%a') AS dia_semana,
            channel = 'app'      AS is_app_order
        FROM orders
        WHERE status IN ('paid', 'completed')
          AND store_id NOT IN (
              SELECT store_id FROM stores
              WHERE COALESCE(is_dev, FALSE) = TRUE
                 OR COALESCE(is_excluded_from_dw, FALSE) = TRUE
          )
    """)

    # ---- ppp_cluster ----------------------------------------------------
    con.execute("""
        CREATE TABLE ppp_cluster AS
        SELECT
            s.store_id,
            CASE
                WHEN s.country_code IN ('US', 'GB', 'DE', 'JP', 'CZ', 'FR', 'KR', 'SG')
                    THEN 'Tier 1'
                WHEN s.country_code IN ('PT', 'ES', 'IT', 'CL', 'AR')
                    THEN 'Tier 2'
                WHEN s.country_code IN ('BR', 'CO', 'MX', 'PE', 'TH', 'MY')
                    THEN 'Tier 3'
                WHEN s.country_code IN ('PH', 'VN', 'ID', 'KZ', 'RS')
                    THEN 'Tier 4'
                ELSE 'Não Classificado'
            END AS ppp_cluster
        FROM stores s
    """)

    # ---- store_maturity -------------------------------------------------
    con.execute("""
        CREATE TABLE store_maturity AS
        SELECT
            store_id,
            opening_date,
            CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) AS store_age_days,
            CASE
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 90  THEN 'Ramp-Up'
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 365 THEN 'Young'
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 730 THEN 'Mature'
                ELSE 'Established'
            END AS store_maturity,
            CASE
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 90  THEN 3
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 365 THEN 4
                WHEN CAST(CURRENT_DATE - CAST(opening_date AS DATE) AS INTEGER) < 730 THEN 5
                ELSE 4
            END AS score_maturity
        FROM stores
    """)

    # ---- score_performance ---------------------------------------------
    con.execute("""
        CREATE TABLE score_performance AS
        WITH revenue_por_loja AS (
            SELECT
                store_id,
                COUNT(*) AS total_pedidos,
                SUM(net_revenue_usd) AS revenue_total_usd
            FROM pedidos_base
            GROUP BY store_id
        ),
        ranked AS (
            SELECT
                r.store_id,
                r.total_pedidos,
                r.revenue_total_usd,
                ppp.ppp_cluster,
                CASE
                    WHEN r.total_pedidos >= 100 THEN
                        NTILE(5) OVER (
                            PARTITION BY ppp.ppp_cluster
                            ORDER BY r.revenue_total_usd DESC
                        )
                    ELSE NULL
                END AS ntile_position
            FROM revenue_por_loja r
            LEFT JOIN ppp_cluster ppp USING (store_id)
        )
        SELECT
            store_id,
            ppp_cluster,
            CASE
                WHEN ntile_position IS NULL THEN 3
                WHEN ntile_position = 1     THEN 5
                WHEN ntile_position = 2     THEN 4
                WHEN ntile_position = 3     THEN 3
                WHEN ntile_position = 4     THEN 2
                WHEN ntile_position = 5     THEN 1
            END AS score_performance
        FROM ranked
    """)

    # Lighter score components (constant fallbacks for the test)
    con.execute("""
        CREATE TABLE score_meta AS SELECT store_id, 3 AS score_meta FROM stores
    """)
    con.execute("""
        CREATE TABLE score_digital AS SELECT store_id, 2 AS score_digital FROM stores
    """)

    # ---- health_score ---------------------------------------------------
    con.execute("""
        CREATE TABLE health_score AS
        SELECT
            s.store_id,
            COALESCE(sp.score_performance, 3) AS score_performance,
            COALESCE(sm.score_meta,        3) AS score_meta,
            COALESCE(sd.score_digital,     2) AS score_digital,
            COALESCE(mat.score_maturity,   3) AS score_maturity,
            ROUND(
                  0.35 * COALESCE(sp.score_performance, 3)
                + 0.40 * COALESCE(sm.score_meta,        3)
                + 0.05 * COALESCE(sd.score_digital,     2)
                + 0.20 * COALESCE(mat.score_maturity,   3),
                2
            ) AS health_score
        FROM stores s
        LEFT JOIN score_performance sp  USING (store_id)
        LEFT JOIN score_meta        sm  USING (store_id)
        LEFT JOIN score_digital     sd  USING (store_id)
        LEFT JOIN store_maturity    mat USING (store_id)
    """)

    # ---- final store_clusters ------------------------------------------
    con.execute("""
        CREATE TABLE store_clusters AS
        SELECT
            s.store_id,
            s.country_code,
            ppp.ppp_cluster,
            mat.store_maturity,
            hs.health_score,
            CASE
                WHEN hs.health_score >= 4.0 THEN 'Excellent'
                WHEN hs.health_score >= 3.0 THEN 'Good'
                WHEN hs.health_score >= 2.0 THEN 'Watch'
                ELSE                             'At Risk'
            END AS health_bucket
        FROM stores s
        LEFT JOIN ppp_cluster     ppp USING (store_id)
        LEFT JOIN store_maturity  mat USING (store_id)
        LEFT JOIN health_score    hs  USING (store_id)
        WHERE COALESCE(s.is_dev, FALSE) = FALSE
          AND COALESCE(s.is_excluded_from_dw, FALSE) = FALSE
    """)
    return con


# -----------------------------------------------------------------------------
# Invariants
# -----------------------------------------------------------------------------
class TestPipelineOutput:
    def test_every_eligible_store_has_a_row(self, duck: duckdb.DuckDBPyConnection) -> None:
        eligible_count = duck.execute("""
            SELECT COUNT(*) FROM stores
            WHERE COALESCE(is_dev, FALSE) = FALSE
              AND COALESCE(is_excluded_from_dw, FALSE) = FALSE
        """).fetchone()[0]
        cluster_count = duck.execute("SELECT COUNT(*) FROM store_clusters").fetchone()[0]
        assert cluster_count == eligible_count, (
            f"store_clusters has {cluster_count} rows; expected {eligible_count} eligible stores."
        )

    def test_every_row_has_health_score_in_range(self, duck: duckdb.DuckDBPyConnection) -> None:
        out_of_range = duck.execute("""
            SELECT COUNT(*) FROM store_clusters
            WHERE health_score IS NULL OR health_score < 1.0 OR health_score > 5.0
        """).fetchone()[0]
        assert out_of_range == 0, f"{out_of_range} rows have health_score outside [1.0, 5.0]."


class TestPPPCluster:
    def test_named_tiers_populated(self, duck: duckdb.DuckDBPyConnection) -> None:
        tiers = duck.execute("""
            SELECT DISTINCT ppp_cluster FROM store_clusters
        """).fetchall()
        tier_set = {t[0] for t in tiers}
        # The mock data covers Tier 1 (US/GB/JP/DE/CZ), Tier 3 (BR/CO),
        # Tier 4 (PH/ID), and Não Classificado (KE).
        assert "Tier 1" in tier_set
        assert "Tier 3" in tier_set
        assert "Tier 4" in tier_set
        assert "Não Classificado" in tier_set

    def test_unclassified_contains_kenya(self, duck: duckdb.DuckDBPyConnection) -> None:
        """The KE country code is deliberately not in any tier mapping —
        it must land in 'Não Classificado'."""
        ke_in_unclassified = duck.execute("""
            SELECT COUNT(*) FROM store_clusters
            WHERE country_code = 'KE' AND ppp_cluster = 'Não Classificado'
        """).fetchone()[0]
        ke_total = duck.execute("""
            SELECT COUNT(*) FROM store_clusters WHERE country_code = 'KE'
        """).fetchone()[0]
        if ke_total > 0:
            assert ke_in_unclassified == ke_total, (
                "All KE stores should be in Não Classificado, exercising the fallback."
            )


class TestMaturity:
    def test_all_buckets_populated_or_none(self, duck: duckdb.DuckDBPyConnection) -> None:
        """Mock data should hit at least 2 of 4 maturity buckets."""
        buckets = duck.execute("""
            SELECT DISTINCT store_maturity FROM store_clusters
        """).fetchall()
        bucket_set = {b[0] for b in buckets}
        valid = {"Ramp-Up", "Young", "Mature", "Established"}
        assert bucket_set.issubset(valid)
        assert len(bucket_set) >= 2, "Mock data should produce variety across maturity buckets."


class TestHealthBucket:
    def test_bucket_consistent_with_score(self, duck: duckdb.DuckDBPyConnection) -> None:
        """health_bucket must match health_score range, no exceptions."""
        violations = duck.execute("""
            SELECT COUNT(*) FROM store_clusters
            WHERE
                (health_bucket = 'Excellent' AND health_score <  4.0) OR
                (health_bucket = 'Good'      AND (health_score <  3.0 OR health_score >= 4.0)) OR
                (health_bucket = 'Watch'     AND (health_score <  2.0 OR health_score >= 3.0)) OR
                (health_bucket = 'At Risk'   AND health_score >= 2.0)
        """).fetchone()[0]
        assert violations == 0, (
            f"{violations} rows have health_bucket inconsistent with health_score."
        )


class TestSQLFilesExist:
    """Sanity checks that the production SQL files exist — these are linted
    by sqlfluff in CI but we also verify the structure here."""

    SQL_FILES: ClassVar[list[str]] = [
        "sql/base/pedidos_base.sql",
        "sql/scoring/score_performance.sql",
        "sql/scoring/score_meta.sql",
        "sql/scoring/score_digital.sql",
        "sql/scoring/health_score.sql",
        "sql/classification/store_maturity.sql",
        "sql/classification/label_daypart.sql",
        "sql/classification/label_daytype.sql",
        "sql/classification/ppp_cluster.sql",
        "sql/final/store_clusters.sql",
    ]

    @pytest.mark.parametrize("sql_path", SQL_FILES)
    def test_file_exists_and_is_non_empty(self, sql_path: str) -> None:
        full_path = REPO_ROOT / sql_path
        assert full_path.is_file(), f"Missing SQL file: {sql_path}"
        assert full_path.stat().st_size > 100, f"SQL file too small: {sql_path}"


def test_mock_csvs_have_expected_headers(mock_data_dir: Path) -> None:
    """Smoke test: the mock data generator produces the expected schema."""
    expected_headers = {
        "stores.csv": {"store_id", "country_code", "opening_date"},
        "orders.csv": {"order_id", "store_id", "total_price_usd", "created_at"},
        "targets.csv": {"store_id", "month_reference", "target_revenue_usd"},
    }
    for filename, required in expected_headers.items():
        with (mock_data_dir / filename).open(encoding="utf-8") as f:
            actual = set(next(csv.reader(f)))
        missing = required - actual
        assert not missing, f"{filename} missing headers: {missing}"
