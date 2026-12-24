"""Automated tests for Phase 5 business questions."""

import json

import pytest

from src.config import REPORTS_DIR


def test_all_12_questions_present_and_validated():
    path = REPORTS_DIR / "questions" / "answers_table.json"
    if not path.exists():
        pytest.skip("Run `python -m src.questions` first")
    items = json.loads(path.read_text(encoding="utf-8"))
    assert len(items) == 12
    assert [x["question_number"] for x in items] == list(range(1, 13))
    assert all(x["pandas_validated"] is True for x in items)
    assert all(len(x["sql_query"]) > 20 for x in items)
    assert all(len(x["exact_answer"]) > 0 for x in items)
