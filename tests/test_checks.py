"""Tests for the rule-based checks (no AI, no database)."""

import pandas as pd
import pytest

from src.sql_agent.checks import check_result, rate_confidence
from src.sql_agent.guardrails import MAX_ROWS

AGREES = {"sql_does": "Counts loans.", "matches": True, "problems": []}


def test_check_result_is_quiet_about_a_normal_table():
    table = pd.DataFrame({"card_type": ["classic", "gold", "junior"], "cards": [659, 88, 145]})
    assert check_result(table) == []


@pytest.mark.parametrize("table, words", [
    (pd.DataFrame({"client_id": []}), "No rows came back"),
    (pd.DataFrame({"total": [None]}), "empty (NULL)"),
    (pd.DataFrame({"client_id": [7, 7, 9]}), "1 row(s) are exact copies"),
    (pd.DataFrame({"n": range(MAX_ROWS)}), "Only the first 1,000 rows"),
])
def test_check_result_warns_about_a_suspicious_table(table, words):
    warnings = check_result(table)
    assert len(warnings) == 1
    assert words in warnings[0]


def answer(warnings=(), assumptions=(), review=AGREES):
    """A small answered-question dict with only the keys rate_confidence() reads."""
    return {"warnings": list(warnings), "assumptions": list(assumptions), "review": review}


def test_nothing_to_worry_about_is_high():
    assert rate_confidence(answer()) == ("high", [])


def test_a_warning_makes_it_medium():
    level, reasons = rate_confidence(answer(warnings=["No rows came back."]))
    assert level == "medium"
    assert reasons == ["No rows came back."]


def test_a_guess_makes_it_medium():
    level, reasons = rate_confidence(answer(assumptions=["'Last month' means December 2026."]))
    assert level == "medium"
    assert reasons == ["The AI guessed: 'Last month' means December 2026."]


def test_the_reviewer_disagreeing_makes_it_low():
    review = {"sql_does": "Counts loans.", "matches": False, "problems": ["Wrong status."]}
    level, reasons = rate_confidence(answer(review=review))
    assert level == "low"
    assert reasons == ["The reviewer says the SQL does not answer the question.",
                       "The reviewer noticed: Wrong status."]


def test_no_review_is_never_high():
    level, reasons = rate_confidence(answer(review=None))
    assert level == "medium"
    assert reasons == ["Nobody reviewed the SQL."]