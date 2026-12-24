"""Automated tests for Phase 6 A/B experiment analysis."""

import json

import pytest

from src.config import REPORTS_DIR


def test_experiment_outputs_consistent_with_q12():
    exp_path = REPORTS_DIR / "experiment" / "experiment_summary.json"
    if not exp_path.exists():
        pytest.skip("Run `python -m src.experiment` first")
    s = json.loads(exp_path.read_text(encoding="utf-8"))
    assert s["srm"]["n_free_delivery"] + s["srm"]["n_control"] == 42000
    assert s["srm"]["n_free_delivery"] == 21098
    assert s["srm"]["n_control"] == 20902

    o = s["outcomes_itt"]["night_orders_per_user"]
    assert round(o["mean_treat"], 4) == 0.7467
    assert round(o["mean_ctrl"], 4) == 0.6501
    assert round(o["pct_lift"], 2) == 14.85
    assert o["ci_low"] < o["diff"] < o["ci_high"]
    assert len(s["weekly_novelty"]) == 8
    assert len(s["city_effects"]) == 4
