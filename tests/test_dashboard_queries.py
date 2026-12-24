"""Automated tests reconciling dashboard DuckDB queries with core reports."""

import json

import pytest

from src.config import DB_PATH, REPORTS_DIR
from src.dashboard_data import get_filter_options, query_filtered_kpis


def test_dashboard_totals_reconcile_with_reports():
    if not DB_PATH.exists():
        pytest.skip("Run `python -m src.warehouse` first")

    opts = get_filter_options()
    res = query_filtered_kpis(
        opts["cities"], opts["hour_bands"], (opts["week_min"], opts["week_max"]), opts["exp_groups"]
    )
    econ = json.loads((REPORTS_DIR / "economics" / "economics_summary.json").read_text(encoding="utf-8"))
    total_orders_report = sum(d["orders"] for d in econ["daypart"])
    total_net_gmv_report = sum(d["net_gmv"] for d in econ["daypart"])
    total_cm_report = sum(d["total_cm"] for d in econ["daypart"])

    assert res["orders"] == total_orders_report
    assert res["kpis"]["net_gmv"] == pytest.approx(total_net_gmv_report, abs=0.05)
    assert res["kpis"]["total_cm"] == pytest.approx(total_cm_report, abs=0.05)


def test_dashboard_empty_filter_and_city_subset():
    if not DB_PATH.exists():
        pytest.skip("Run `python -m src.warehouse` first")

    opts = get_filter_options()
    hyd_res = query_filtered_kpis(["Hyderabad"], ["Night (00-04)"], (9, 16), opts["exp_groups"])
    assert hyd_res["orders"] == 5061
    assert hyd_res["kpis"]["cm_per_order"] == pytest.approx(-52.14, abs=0.02)

    # Impossible city filter returns clean empty state
    empty_res = query_filtered_kpis(["NonExistentCity"], ["Night (00-04)"], (9, 16), opts["exp_groups"])
    assert empty_res["orders"] == 0
