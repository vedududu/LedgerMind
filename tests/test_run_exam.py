"""Tests for the exam runner, with a FAKE agent, a tiny database and a tiny exam (no AI)."""

import json

import pandas as pd
import pytest

from src.evaluation import run_exam

EXAM = [
    {"id": "T1", "category": "simple", "expect": "answer", "question": "Which numbers are bigger than 3?",
     "gold_sql": "SELECT n FROM numbers WHERE n > 3"},
    {"id": "T2", "category": "simple", "expect": "answer", "question": "How many numbers are there?",
     "gold_sql": "SELECT COUNT(*) FROM numbers"},
    {"id": "T3", "category": "refuse", "expect": "refuse", "question": "What is the phone number of client 1?"},
]


@pytest.fixture
def exam_file(tmp_path, monkeypatch):
    """A tiny exam file, with results written into the temporary folder instead of evals/results."""
    monkeypatch.setattr(run_exam, "RESULTS_DIR", tmp_path / "results")
    path = tmp_path / "tiny.json"
    path.write_text(json.dumps(EXAM), encoding="utf-8")
    return path


def fake_agent(monkeypatch, crash_on=None):
    """'The agent': right for T1, wrong for T2 (says 4, the right answer is 5), refuses T3. Returns the list of questions asked."""
    asked = []

    def ask(question, db_path=None, usage_log=None):
        asked.append(question)
        usage_log.append({"in": 100, "out": 10})
        if question == crash_on:
            raise RuntimeError("Rate limit reached")
        if question.startswith("Which numbers"):
            return {"status": "answered", "table": pd.DataFrame({"n": [4, 5]}), "sql": "SELECT ...", "confidence": "high"}
        if question.startswith("How many"):
            return {"status": "answered", "table": pd.DataFrame({"count": [4]}), "sql": "SELECT ...", "confidence": "high"}
        return {"status": "refused", "table": None, "sql": ""}

    monkeypatch.setattr(run_exam, "ask_database", ask)
    return asked


def read(path):
    return {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))}


def test_every_question_is_asked_marked_and_saved(monkeypatch, exam_file, numbers_db):
    fake_agent(monkeypatch)
    path = run_exam.run_exam(exam_file, "run1", db_path=numbers_db)
    results = read(path)
    assert path.name == "tiny_run1.json"
    assert [results[i]["right"] for i in ("T1", "T2", "T3")] == [True, False, True]
    assert results["T2"]["reason"] == "different values"
    assert results["T1"]["tokens_in"] == 100


def test_a_second_run_only_asks_what_is_missing(monkeypatch, exam_file, numbers_db):
    asked = fake_agent(monkeypatch)
    run_exam.run_exam(exam_file, "run1", limit=1, db_path=numbers_db)
    run_exam.run_exam(exam_file, "run1", db_path=numbers_db)
    assert len(asked) == 3  # T1 once, then only T2 and T3


def test_a_crash_is_saved_as_wrong_and_asked_again_next_time(monkeypatch, exam_file, numbers_db):
    fake_agent(monkeypatch, crash_on="How many numbers are there?")
    path = run_exam.run_exam(exam_file, "run1", db_path=numbers_db)
    first = read(path)["T2"]
    assert first["status"] == "crashed"
    assert first["right"] is False
    assert "Rate limit" in first["message"]

    asked = fake_agent(monkeypatch)  # the "rate limit" is over
    run_exam.run_exam(exam_file, "run1", db_path=numbers_db)
    assert asked == ["How many numbers are there?"]  # only the crashed one was asked again
    assert read(path)["T2"]["status"] == "answered"