"""Tests for the SQL worker. A fake ask_database stands in for Part A, so there are no AI calls."""

import json

import pandas as pd
import pytest

from src.team.sql_worker import format_value, sql_worker, table_to_sentence


def part_a_result(**changes):
    """What Part A's ask_database returns for a normal answered question; tests change a few boxes."""
    result = {
        "question": "How many loans?", "status": "answered", "sql": "SELECT COUNT(*) AS total_loans FROM loans",
        "explanation": "Counts every loan.", "assumptions": [], "clarifying_question": "",
        "ran_sql": "SELECT COUNT(*) AS total_loans FROM loans LIMIT 1000",
        "table": pd.DataFrame({"total_loans": [682]}), "message": "", "warnings": [], "review": None,
        "confidence": "high", "confidence_reasons": [], "errors_fixed": [],
    }
    result.update(changes)
    return result


def fake_ask(result):
    """A stand-in for ask_database that always returns the given result."""
    return lambda question: result


@pytest.mark.parametrize(
    "value, text",
    [(682, "682"), (2645000, "2,645,000"), (151410.1759, "151,410.18"), ("gold", "gold"), (None, "empty"), (float("nan"), "empty")],
)
def test_format_value(value, text):
    assert format_value(value) == text


def test_one_number_becomes_one_sentence():
    assert table_to_sentence(pd.DataFrame({"total_loans": [682]})) == "The answer is 682 (total loans)."


def test_a_short_table_lists_every_row():
    table = pd.DataFrame({"status": ["finished_paid", "running_ok"], "loan_count": [203, 403]})
    assert table_to_sentence(table) == "Found 2 rows (status, loan count): finished_paid, 203; running_ok, 403."


def test_a_long_table_lists_only_the_first_rows():
    table = pd.DataFrame({"district": [f"D{i}" for i in range(1, 9)]})
    sentence = table_to_sentence(table)
    assert sentence.startswith("Found 8 rows (district). The first 5: D1; D2; D3; D4; D5")
    assert "D6" not in sentence


def test_an_empty_table_says_nothing_was_found():
    assert table_to_sentence(pd.DataFrame({"client_id": []})) == "No matching records were found."


def test_an_answered_result_becomes_an_answered_slip_with_the_sql_as_source():
    slip = sql_worker("How many loans?", ask=fake_ask(part_a_result()))
    assert slip["agent"] == "sql"
    assert slip["status"] == "answered"
    assert slip["answer"] == "The answer is 682 (total loans)."
    assert slip["confidence"] == "high"
    assert slip["sources"] == ["SQL: SELECT COUNT(*) AS total_loans FROM loans LIMIT 1000"]  # the SQL that really ran
    saved = json.loads(json.dumps(slip))  # fails if the slip holds anything but plain data
    assert saved["details"]["table"] == {"columns": ["total_loans"], "rows": [[682]]}


@pytest.mark.parametrize(
    "changes, status, answer_part",
    [
        ({"status": "needs_clarification", "clarifying_question": "Best by balance or by loans?"},
         "needs_clarification", "Best by balance or by loans?"),
        ({"status": "refused", "explanation": "The database has no email addresses."},
         "cannot_answer", "no email addresses"),
        ({"status": "blocked", "message": "Only SELECT statements are allowed."},
         "cannot_answer", "blocked by the safety rules"),
        ({"status": "timeout", "message": "The query took longer than 5 seconds."}, "error", "timeout"),
        ({"status": "sql_error", "message": "no such column: amout"}, "error", "no such column"),
    ],
)
def test_every_part_a_status_becomes_the_right_slip(changes, status, answer_part):
    slip = sql_worker("q", ask=fake_ask(part_a_result(table=None, confidence=None, **changes)))
    assert slip["status"] == status
    assert answer_part in slip["answer"]
    assert slip["confidence"] is None


def test_the_worker_never_crashes_when_the_agent_fails():
    def broken_ask(question):
        raise RuntimeError("No GROQ_API_KEY found")

    slip = sql_worker("q", ask=broken_ask)
    assert slip["status"] == "error"
    assert "No GROQ_API_KEY found" in slip["answer"]