"""Tests for the routing question sets and their loader. No AI: only reading and checking files."""

import json

import pytest

from src.evaluation.routing_exam import ROUTES, load_routing_questions

PRACTICE = "evals/routing_practice.json"
HELDOUT = "evals/routing_heldout.json"


@pytest.mark.parametrize("path, prefix", [(PRACTICE, "RP"), (HELDOUT, "RH")])
def test_the_real_question_sets_load_and_cover_every_route(path, prefix):
    questions = load_routing_questions(path)
    assert {q["route"] for q in questions} == set(ROUTES)
    assert all(q["id"].startswith(prefix) for q in questions)


def test_practice_and_heldout_share_no_question():
    practice = {q["question"].lower() for q in load_routing_questions(PRACTICE)}
    heldout = {q["question"].lower() for q in load_routing_questions(HELDOUT)}
    assert practice.isdisjoint(heldout)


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