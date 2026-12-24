"""Automated tests verifying safe Report-Backed Fallback Mode & missing-report handling."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.chatbot as chatbot_mod
import src.dashboard_data as dd_mod
from src.config import PROJECT_ROOT, REPORTS_DIR


def test_fallback_helpers_when_db_missing(monkeypatch, tmp_path: Path):
    fake_db = tmp_path / "does_not_exist.duckdb"
    monkeypatch.setattr(dd_mod, "DB_PATH", fake_db)
    monkeypatch.setattr(chatbot_mod, "DB_PATH", fake_db)

    assert dd_mod.is_database_available() is False
    assert dd_mod.get_filter_options() is None

    chat_res = chatbot_mod.answer_question("What is the net GMV by city since launch?")
    assert chat_res["supported"] is False
    assert chat_res["engine"] == "unavailable"
    assert chat_res["data"] is None
    assert "fallback" in chat_res["explanation"].lower()


def test_report_backed_overview_matches_live_db_totals():
    if not dd_mod.is_database_available():
        pytest.skip("Local DuckDB not available")

    rb = dd_mod.build_report_backed_overview()
    assert rb is not None

    opts = dd_mod.get_filter_options()
    live = dd_mod.query_filtered_kpis(
        opts["cities"], opts["hour_bands"], (opts["week_min"], opts["week_max"]), opts["exp_groups"]
    )

    assert rb["orders"] == live["orders"] == 173726
    assert rb["kpis"]["night_orders"] == 29343
    assert rb["kpis"]["net_gmv"] == pytest.approx(live["kpis"]["net_gmv"], abs=0.05)
    assert rb["kpis"]["total_cm"] == pytest.approx(live["kpis"]["total_cm"], abs=0.05)
    assert rb["kpis"]["store_cost_total"] == pytest.approx(live["kpis"]["store_cost_total"], abs=0.05)
    assert rb["kpis"]["cm_per_order"] == pytest.approx(live["kpis"]["cm_per_order"], abs=0.01)


def test_missing_reports_return_none_safely(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(dd_mod, "REPORTS_DIR", tmp_path)
    assert dd_mod.load_json_report("economics/economics_summary.json") is None
    assert dd_mod.load_csv_report("economics/unit_economics_by_daypart.csv") is None
    assert dd_mod.build_report_backed_overview() is None


def test_streamlit_apptest_live_mode():
    if not dd_mod.is_database_available():
        pytest.skip("Local DuckDB not available")
    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception
    # Check Ask the Data works in live mode
    at.sidebar.radio[0].set_value("Ask the Data").run()
    assert not at.exception


def test_streamlit_apptest_fallback_mode_all_pages(monkeypatch, tmp_path: Path):
    fake_db = tmp_path / "missing.duckdb"
    monkeypatch.setattr(dd_mod, "DB_PATH", fake_db)
    monkeypatch.setattr(chatbot_mod, "DB_PATH", fake_db)
    monkeypatch.setattr(dd_mod, "REPORTS_DIR", REPORTS_DIR)

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception

    pages = [
        "Executive Overview",
        "Unit Economics",
        "Data Quality & Audit",
        "Experiment (A/B Test)",
        "12 Business Questions",
        "Customer Behavior",
        "Demand Forecast",
        "Ask the Data",
    ]
    for page_name in pages:
        at.sidebar.radio[0].set_value(page_name).run()
        assert not at.exception, f"Exception on fallback page: {page_name}"
        if page_name == "Ask the Data":
            # Confirm SQL execution disabled warning is displayed
            assert any("unavailable" in w.value.lower() for w in at.warning)


def test_streamlit_apptest_missing_reports_no_crash(monkeypatch, tmp_path: Path):
    fake_db = tmp_path / "missing.duckdb"
    empty_reports = tmp_path / "empty_reports"
    empty_reports.mkdir()
    monkeypatch.setattr(dd_mod, "DB_PATH", fake_db)
    monkeypatch.setattr(chatbot_mod, "DB_PATH", fake_db)
    monkeypatch.setattr(dd_mod, "REPORTS_DIR", empty_reports)

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception

    for page_name in [
        "Executive Overview",
        "Unit Economics",
        "Data Quality & Audit",
        "Experiment (A/B Test)",
        "12 Business Questions",
        "Customer Behavior",
        "Demand Forecast",
        "Ask the Data",
    ]:
        at.sidebar.radio[0].set_value(page_name).run()
        assert not at.exception, f"Exception with missing reports on page: {page_name}"
