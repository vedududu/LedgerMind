"""Tests for the routing exam: the question files, the loader and the marking. A fake router: no Groq calls."""

import json

import pytest

from src.evaluation.routing_exam import ROUTES, load_routing_questions, print_report, run_routing_exam
from src.team.router import decision

PRACTICE = "evals/routing_practice.json"
HELDOUT = "evals/routing_heldout.json"
ACTION_PRACTICE = "evals/routing_action_practice.json"
ACTION_HELDOUT = "evals/routing_action_heldout.json"
QUESTION_ROUTES = set(ROUTES) - {"action"}  # the B3 sets were written before the action route existed


@pytest.mark.parametrize("path, prefix, routes", [
    (PRACTICE, "RP", QUESTION_ROUTES), (HELDOUT, "RH", QUESTION_ROUTES),
    (ACTION_PRACTICE, "AP", set(ROUTES)), (ACTION_HELDOUT, "AH", set(ROUTES)),
])
def test_the_real_question_sets_load_and_cover_their_routes(path, prefix, routes):
    questions = load_routing_questions(path)
    assert {q["route"] for q in questions} == routes
    assert all(q["id"].startswith(prefix) for q in questions)


def test_no_question_is_in_two_sets():
    sets = [{q["question"].lower() for q in load_routing_questions(path)}
            for path in (PRACTICE, HELDOUT, ACTION_PRACTICE, ACTION_HELDOUT)]
    assert sum(len(s) for s in sets) == len(set().union(*sets))


def write(tmp_path, questions):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    return path


GOOD = {"id": "X1", "route": "sql", "kind": "plain", "question": "How many loans are there?"}


def test_a_well_written_file_loads(tmp_path):
    assert load_routing_questions(write(tmp_path, [GOOD])) == [GOOD]


@pytest.mark.parametrize(
    "questions, message",
    [
        ([{**GOOD, "question": "   "}], "has no 'question'"),
        ([{k: v for k, v in GOOD.items() if k != "kind"}], "has no 'kind'"),
        ([GOOD, {**GOOD, "question": "Another one?"}], "used twice"),
        ([{**GOOD, "route": "actions"}], "route must be one of"),
        ([{**GOOD, "kind": "hard"}], "kind must be one of"),
    ],
)
def test_a_badly_written_file_is_refused_with_a_clear_message(tmp_path, questions, message):
    with pytest.raises(ValueError, match=message):
        load_routing_questions(write(tmp_path, questions))


SQL_Q = {"id": "X1", "route": "sql", "kind": "plain", "question": "How many loans are there?"}
DOCS_Q = {"id": "X2", "route": "docs", "kind": "tricky", "question": "How many days do I have to dispute a payment?"}
BOTH_Q = {"id": "X3", "route": "both", "kind": "plain", "question": "How many gold cards, and what is their limit?"}


def fake_router(question, usage_log=None):
    """Falls for the 'how many' trap and splits the both question; 300 tokens per call."""
    usage_log.append({"in": 300, "out": 40})
    if "gold" in question:
        return decision("both", "How many gold cards?", "What is the gold card limit?", reason="records and a rule")
    return decision("sql", sql_question=question, reason="it says how many")


def test_the_exam_marks_a_question_right_only_for_exactly_its_route():
    records = run_routing_exam([SQL_Q, DOCS_Q, BOTH_Q], route=fake_router)
    assert [(r["id"], r["got"], r["right"]) for r in records] == [("X1", "sql", True), ("X2", "sql", False), ("X3", "both", True)]
    assert (records[2]["sql_question"], records[2]["docs_question"]) == ("How many gold cards?", "What is the gold card limit?")
    assert records[0]["tokens_in"] == 300


def test_a_safe_fallback_to_both_still_counts_as_wrong():
    def falling_back(question, usage_log=None):
        return decision("both", question, question, problems=["the AI's reply was not JSON: asked both desks"])

    [record] = run_routing_exam([SQL_Q], route=falling_back)
    assert (record["got"], record["right"]) == ("both", False)
    assert record["problems"] == ["the AI's reply was not JSON: asked both desks"]


def test_the_report_shows_scores_the_mix_up_table_cost_and_mistakes(capsys):
    print_report(run_routing_exam([SQL_Q, DOCS_Q, BOTH_Q], route=fake_router), "fake.json")
    out = capsys.readouterr().out
    assert "sql           1/1 (100%)" in out
    assert "docs          0/1 (0%)" in out
    assert "TOTAL         2/3 (67%)" in out
    assert "tricky questions 0/1 (0%)" in out
    assert "  docs                 1        ." in out  # the docs question went to sql
    assert "Cost: 900 tokens in + 120 out for 3 questions · replies the code had to fix: 0" in out
    assert "X2 [tricky] How many days do I have to dispute a payment?\n      should be docs, got sql" in out
    assert "X3 sql:  How many gold cards?\n       docs: What is the gold card limit?" in out