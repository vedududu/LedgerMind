"""Tests for the combiner. Hand-made slips and a fake AI, so there are no Groq calls."""

import json

import pytest

from src.team.combiner import NO_REPLY, NOT_ANSWERED, OUT_OF_SCOPE, RULES, combine, lowest, numbers_in
from src.team.reply import make_reply

Q = "How many loans are running in debt, and what happens when a repayment is missed?"
SQL_OK = make_reply("sql", "q", "answered", "The answer is 45 (loans running in debt).", "high", ["SQL: SELECT COUNT(*) ..."])
DOCS_OK = make_reply("docs", "q", "answered", "Penalty interest is charged and a letter is sent after 15 days.", "medium",
                     ["Loans Policy > Missed payments"])
SQL_NO = make_reply("sql", "q", "cannot_answer", "I cannot answer this from the bank's database: no such data.")
DOCS_NO = make_reply("docs", "q", "cannot_answer", "The bank's policies do not cover this question.")
SQL_ASKS = make_reply("sql", "q", "needs_clarification", "What do you mean by 'best'?")
SQL_ERR = make_reply("sql", "q", "error", "The SQL agent failed: database is locked")


def no_ai(*args, **kwargs):
    raise AssertionError("the AI must not be called")


def fake_ai(answer):
    """A fake AI that joins answers with a chosen text and remembers what it was shown."""
    seen = []

    def ask(prompt, system=None, json_reply=False, usage_log=None):
        seen.append((prompt, system, json_reply))
        return json.dumps({"answer": answer})

    return ask, seen


@pytest.mark.parametrize("labels, expected", [(["high"], "high"), (["high", "medium"], "medium"), (["low", "high"], "low")])
def test_lowest_picks_the_least_sure_label(labels, expected):
    assert lowest(labels) == expected


def test_numbers_are_found_and_written_plainly():
    assert numbers_in("₹1,20,000 over 24 months, from 2026.") == {"120000", "24", "2026"}
    assert numbers_in("₹8,000.00 and 151,410.18 and 30.50") == {"8000", "151410.18", "30.5"}


def test_clarify_and_out_of_scope_need_no_desk_and_no_ai():
    asked = combine(Q, {"route": "clarify", "clarifying_question": "Which account?"}, [], ask=no_ai)
    assert (asked["status"], asked["answer"], asked["confidence"]) == ("needs_clarification", "Which account?", None)
    refused = combine(Q, {"route": "out_of_scope"}, [], ask=no_ai)
    assert (refused["status"], refused["answer"]) == ("cannot_answer", OUT_OF_SCOPE)


def test_one_answered_slip_is_used_as_it_is_without_an_ai_call():
    final = combine(Q, {"route": "sql"}, [SQL_OK], ask=no_ai)
    assert (final["status"], final["answer"], final["confidence"]) == ("answered", SQL_OK["answer"], "high")
    assert final["sources"] == ["SQL: SELECT COUNT(*) ..."]


def test_a_second_opinion_answer_is_used_without_a_partial_note():
    final = combine(Q, {"route": "docs"}, [DOCS_NO, SQL_OK], ask=no_ai)  # docs could not, then sql did
    assert (final["status"], final["answer"], final["problems"]) == ("answered", SQL_OK["answer"], [])


def test_two_answered_slips_are_joined_by_one_ai_call():
    ask, seen = fake_ai("45 loans are running in debt; a missed repayment brings penalty interest and a letter after 15 days.")
    final = combine(Q, {"route": "both"}, [SQL_OK, DOCS_OK], ask=ask)
    assert final["answer"].startswith("45 loans are running in debt")
    assert (final["confidence"], final["problems"]) == ("medium", [])  # the lowest of high and medium
    assert final["sources"] == ["SQL: SELECT COUNT(*) ...", "Loans Policy > Missed payments"]
    [(prompt, system, json_reply)] = seen
    assert SQL_OK["answer"] in prompt and DOCS_OK["answer"] in prompt
    assert (system, json_reply) == (RULES, True)


def test_a_joined_answer_with_a_new_number_is_not_trusted():
    ask, _ = fake_ai("46 loans are running in debt; a letter is sent after 15 days.")  # 46 is not on the slips
    final = combine(Q, {"route": "both"}, [SQL_OK, DOCS_OK], ask=ask)
    assert final["answer"] == f"{SQL_OK['answer']} {DOCS_OK['answer']}"
    assert "numbers that are not on the slips (46)" in final["problems"][0]


def test_a_number_from_the_question_is_allowed():
    ask, _ = fake_ai("In 2026, 45 loans were running in debt; a letter is sent after 15 days.")
    final = combine("How many loans were in debt in 2026, and what is the rule?", {"route": "both"}, [SQL_OK, DOCS_OK], ask=ask)
    assert final["problems"] == []


def broken_ai(*args, **kwargs):
    raise TimeoutError("Groq did not answer")


@pytest.mark.parametrize("ask, problem", [(broken_ai, "Groq did not answer"), (fake_ai("  ")[0], "was empty")])
def test_a_crashed_ai_or_an_empty_answer_shows_both_answers_one_after_the_other(ask, problem):
    final = combine(Q, {"route": "both"}, [SQL_OK, DOCS_OK], ask=ask)
    assert final["answer"] == f"{SQL_OK['answer']} {DOCS_OK['answer']}"
    assert problem in final["problems"][0]


def test_half_an_answer_to_a_two_part_question_says_so_and_is_at_most_medium():
    final = combine(Q, {"route": "both"}, [SQL_OK, DOCS_NO], ask=no_ai)
    assert final["status"] == "answered"
    assert final["answer"] == f"{SQL_OK['answer']} (Only part of the question could be answered: {DOCS_NO['answer']})"
    assert final["confidence"] == "medium"  # high, capped at medium
    assert final["problems"] == ["only part of the question was answered"]


@pytest.mark.parametrize(
    "route, slips, status, answer",
    [
        ("docs", [DOCS_NO], "cannot_answer", DOCS_NO["answer"]),
        ("both", [SQL_NO, DOCS_NO], "cannot_answer", NOT_ANSWERED),
        ("both", [SQL_ASKS, DOCS_NO], "needs_clarification", SQL_ASKS["answer"]),
        ("sql", [SQL_ERR], "error", SQL_ERR["answer"]),
        ("sql", [], "error", NO_REPLY),
    ],
)
def test_when_no_slip_answered_the_final_answer_is_honest(route, slips, status, answer):
    final = combine(Q, {"route": route}, slips, ask=no_ai)
    assert (final["status"], final["answer"], final["confidence"], final["sources"]) == (status, answer, None, [])