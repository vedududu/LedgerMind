"""Tests for the retrieval exam (no models, no internet: a fake search stands in for the real one)."""

import json
from pathlib import Path

import pytest

from src.docs_agent.chunker import load_chunks
from src.evaluation.docs_exam import (
    choose_gate, first_right_rank, gate_decisions, hits_at, load_docs_questions, print_report, run_docs_exam,
)

PROJECT = Path(__file__).resolve().parents[1]

CHUNK_IDS = ["fees-01", "cards-03"]
GOOD = [
    {"id": "T1", "category": "direct", "expect": "found", "chunks": ["fees-01"], "question": "Fee?"},
    {"id": "T2", "category": "not_covered", "expect": "not_found", "question": "Opening hours?"},
]


def write(tmp_path, questions):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    return path


def test_a_good_question_set_loads(tmp_path):
    assert load_docs_questions(write(tmp_path, GOOD), CHUNK_IDS) == GOOD


@pytest.mark.parametrize("bad, problem", [
    ({"id": "T3", "category": "direct", "expect": "found", "chunks": ["fees-01"]}, "has no 'question'"),
    ({"id": "T1", "category": "direct", "expect": "found", "chunks": ["fees-01"], "question": "Again?"}, "used twice"),
    ({"id": "T3", "category": "direct", "expect": "maybe", "question": "Fee?"}, "expect must be one of"),
    ({"id": "T3", "category": "direct", "expect": "found", "question": "Fee?"}, "needs chunks"),
    ({"id": "T3", "category": "not_covered", "expect": "not_found", "chunks": ["fees-01"], "question": "Hours?"}, "only those"),
    ({"id": "T3", "category": "direct", "expect": "found", "chunks": ["loans-09"], "question": "Loan?"}, "no chunk called"),
])
def test_a_badly_written_question_is_refused(tmp_path, bad, problem):
    with pytest.raises(ValueError, match=problem):
        load_docs_questions(write(tmp_path, GOOD + [bad]), CHUNK_IDS)


@pytest.mark.parametrize("name", ["docs_practice.json", "docs_heldout.json"])
def test_the_real_question_sets_are_well_formed(name):
    questions = load_docs_questions(PROJECT / "evals" / name, [c["id"] for c in load_chunks()])
    assert {q["expect"] for q in questions} == {"found", "not_found"}


def record(expect, rank, best_score, category="direct"):
    return {"id": "X", "category": category, "expect": expect, "question": "Q?",
            "right_chunks": [], "top": [], "rank": rank, "best_score": best_score}


def test_first_right_rank_finds_the_first_right_chunk():
    assert first_right_rank(["a", "b", "c"], ["c", "b"]) == 2
    assert first_right_rank(["a", "b"], ["z"]) is None


def test_run_docs_exam_records_rank_and_best_score_for_every_question():
    answers = {
        "Fee?": {"chunks": [{"id": "cards-03"}, {"id": "fees-01"}], "best_score": 4.0},
        "Opening hours?": {"chunks": [{"id": "cards-03"}], "best_score": -9.0},
    }
    records = run_docs_exam(GOOD, search=lambda question: answers[question])
    assert [(r["id"], r["rank"], r["best_score"]) for r in records] == [("T1", 2, 4.0), ("T2", None, -9.0)]
    assert records[0]["top"] == ["cards-03", "fees-01"]


def test_hits_at_k_counts_only_found_questions():
    records = [record("found", 1, 5.0), record("found", 3, 2.0), record("found", None, -1.0), record("not_found", None, -9.0)]
    assert hits_at(records, 1) == (1, 3)
    assert hits_at(records, 3) == (2, 3)


def test_gate_decisions_let_through_at_or_above_the_gate():
    records = [record("found", 1, -5.0), record("found", 1, -6.0), record("not_found", None, -5.0), record("not_found", None, -9.0)]
    assert gate_decisions(records, -5.0) == (1, 1)


def test_choose_gate_picks_the_most_right_decisions_and_a_tie_goes_to_the_lower_gate():
    records = [record("found", 1, 2.0), record("found", 1, -4.0), record("not_found", None, -3.0), record("not_found", None, -8.0)]
    # gates -6.0 and -0.5 both get 3 of 4 right; the rule picks the lower one
    assert choose_gate(records) == -6.0


def test_print_report_shows_the_numbers_and_the_misses(capsys):
    records = [record("found", 1, 5.0), record("found", None, -6.0, "reworded"), record("not_found", None, -2.0, "not_covered")]
    print_report(records, "test.json", gate=-5.0)
    out = capsys.readouterr().out
    assert "hit@1 1/2 (50%)" in out
    assert "right decisions:                             1/3 (33%)" in out
    assert "rank -" in out