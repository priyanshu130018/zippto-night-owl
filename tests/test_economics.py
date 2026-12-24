"""Automated tests for Phase 4 DuckDB warehouse and unit economics."""

import duckdb
import pytest

from src.config import DB_PATH


@pytest.fixture
def con():
    if not DB_PATH.exists():
        pytest.skip("Run `python -m src.warehouse` first")
    conn = duckdb.connect(str(DB_PATH), read_only=True)
    yield conn
    conn.close()


def test_store_night_calendar_complete_and_reconciled(con):
    row = con.execute("""
        SELECT
            COUNT(*) AS total_sn,
            MIN(week_num) AS min_wk,
            MAX(week_num) AS max_wk,
            SUM(store_night_fixed_cost) AS total_cost,
            SUM(CASE WHEN night_order_count > 0 THEN store_night_fixed_cost ELSE 0 END) AS active_cost,
            SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0 END) AS zero_cost
        FROM night_store_night_facts
    """).fetchone()
    total_sn, min_wk, max_wk, total_cost, active_cost, zero_cost = row
    assert total_sn == 16 * 56  # 16 night-enabled stores x 56 nights
    assert min_wk == 9
    assert max_wk == 16
    assert total_cost == pytest.approx(896 * 2300.0)
    assert active_cost + zero_cost == pytest.approx(total_cost)


def test_no_night_orders_at_disabled_stores(con):
    bad = con.execute("""
        SELECT COUNT(*)
        FROM fact_delivered_orders o
        JOIN dim_stores s ON o.store_id = s.store_id
        WHERE o.is_post_launch = TRUE AND o.is_night = TRUE AND s.night_enabled = FALSE
    """).fetchone()[0]
    assert bad == 0


def test_delivered_row_count_matches_economics_view(con):
    fact_cnt = con.execute("SELECT COUNT(*) FROM fact_delivered_orders").fetchone()[0]
    view_cnt = con.execute("SELECT COUNT(*) FROM v_order_economics").fetchone()[0]
    assert fact_cnt == view_cnt == 316981


def test_rider_cost_and_packaging_mapping(con):
    bad = con.execute("""
        SELECT COUNT(*)
        FROM v_order_economics
        WHERE (is_night AND rider_cost != 58.0)
           OR (packaging_cost != 7.0)
    """).fetchone()[0]
    assert bad == 0
