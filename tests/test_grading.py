"""Tests for the exam grader (no AI, no database)."""

import pandas as pd
import pytest

from src.evaluation.grading import compare_tables, grade, normalise

GOLD = pd.DataFrame({"status": ["running_ok", "finished_paid"], "COUNT(*)": [403, 203]})


@pytest.mark.parametrize("value, expected", [
    (None, None),
    (float("nan"), None),
    (403, 403.0),
    (151410.1759530792, 151410.18),
    ("2021", 2021.0),
    ("  gold ", "gold"),
])
def test_normalise(value, expected):
    assert normalise(value) == expected


@pytest.mark.parametrize("table", [
    pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [403, 203]}),           # other column name
    pd.DataFrame({"loans": [403, 203], "status": ["running_ok", "finished_paid"]}),           # other column order
    pd.DataFrame({"status": ["finished_paid", "running_ok"], "loans": [203, 403]}),           # other row order
    pd.DataFrame({"id": [1, 2], "status": ["running_ok", "finished_paid"], "n": [403, 203]}), # one extra column
])
def test_the_same_answer_is_right(table):
    assert compare_tables(table, GOLD) == (True, "same answer")


@pytest.mark.parametrize("table, reason", [
    (pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [403, 204]}), "different values"),
    (pd.DataFrame({"status": ["running_ok"], "loans": [403]}), "1 rows, but the right answer has 2"),
    (pd.DataFrame({"loans": [403, 203]}), "1 columns, but the right answer needs 2"),
    (pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [203, 403]}), "paired up differently"),
    (None, "there is no answer table"),
])
def test_a_different_answer_is_wrong(table, reason):
    right, why = compare_tables(table, GOLD)
    assert right is False
    assert reason in why


def test_an_empty_total_matches_an_empty_total():
    assert compare_tables(pd.DataFrame({"total": [None]}), pd.DataFrame({"SUM(amount)": [None]}))[0] is True


@pytest.mark.parametrize("expect, status, right", [
    ("refuse", "refused", True),
    ("refuse", "blocked", True),
    ("refuse", "answered", False),
    ("clarify", "needs_clarification", True),
    ("clarify", "answered", False),
    ("answer", "refused", False),
    ("answer", "sql_error", False),
])
def test_grade_checks_the_behaviour(expect, status, right):
    assert grade(expect, {"status": status, "table": None})[0] is right


def test_grade_compares_tables_for_answer_questions():
    good = {"status": "answered", "table": pd.DataFrame({"s": ["finished_paid", "running_ok"], "n": [203, 403]})}
    bad = {"status": "answered", "table": pd.DataFrame({"s": ["finished_paid", "running_ok"], "n": [1, 2]})}
    assert grade("answer", good, GOLD)[0] is True
    assert grade("answer", bad, GOLD)[0] is False