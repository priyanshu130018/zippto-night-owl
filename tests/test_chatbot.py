"""Automated tests for Phase 10 safe read-only Ask the Data chatbot."""

import pytest

from src.chatbot import answer_question, validate_readonly_sql
from src.config import DB_PATH


def test_validate_readonly_sql_blocks_mutations():
    ok, _ = validate_readonly_sql("DROP TABLE fact_delivered_orders;")
    assert ok is False
    ok, _ = validate_readonly_sql("DELETE FROM fact_delivered_orders WHERE 1=1")
    assert ok is False
    ok, _ = validate_readonly_sql("SELECT 1; SELECT 2")
    assert ok is False
    ok, _ = validate_readonly_sql("SELECT * FROM read_csv_auto('secret.csv')")
    assert ok is False
    ok, _ = validate_readonly_sql("SELECT COUNT(*) FROM fact_delivered_orders")
    assert ok is True


def test_answer_question_supported_and_unsupported():
    if not DB_PATH.exists():
        pytest.skip("Run `python -m src.warehouse` first")

    res = answer_question("What is the net GMV by city since launch?")
    assert res["supported"] is True
    assert res["data"] is not None
    assert len(res["data"]) == 4

    res_bad = answer_question("What is the weather in Bengaluru tomorrow and what SKU sold most?")
    assert res_bad["supported"] is False
    assert res_bad["data"] is None
