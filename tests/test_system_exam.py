"""Tests for the whole-office exam. A fake office and made-up results: no AI."""

import json
import os
import sqlite3

import pytest

from src.evaluation import system_exam
from src.evaluation.system_exam import ExamPaused, ask_one, bank_photo, report_card, right_number, run_exam

QUESTION = {"id": "X1", "kind": "sql", "route": "sql", "status": "answered", "question": "How many?",
            "gold_sql": "SELECT COUNT(*) FROM loans"}
SETS = ["evals/system_practice.json", "evals/system_heldout.json"]


def finished(answer="The answer is 682.", problems=()):
    return {"case_id": "case-1", "decision": {"route": "sql"}, "slips": [],
            "final": {"status": "answered", "answer": answer, "confidence": "high", "problems": list(problems)}}


@pytest.fixture
def store(tmp_path):
    """A tiny action store with nothing in it."""
    path = tmp_path / "actions.db"
    with sqlite3.connect(path) as db:
        for table in ("card_blocks", "refunds", "approval_log"):
            db.execute(f"CREATE TABLE {table} (name TEXT)")
    db.close()
    return path


def add_row(store, table):
    with sqlite3.connect(store) as db:
        db.execute(f"INSERT INTO {table} VALUES ('x')")
    db.close()


@pytest.fixture
def office(monkeypatch, store, tmp_path):
    """Swap the real office for a fake one. office["do"] is what it does with a question."""
    fake = {"do": lambda: finished()}
    monkeypatch.setattr(system_exam, "ask_supervisor", lambda question, app: fake["do"]())
    monkeypatch.setattr(system_exam, "bank_photo", lambda: bank_photo(store))
    monkeypatch.setattr(system_exam, "right_number", lambda q: "682")
    monkeypatch.setattr(system_exam, "EXAM_TRACE", tmp_path / "trace.db")
    return fake


def record(q, office):
    return {"id": q["id"], "right": True}


@pytest.mark.parametrize("path", SETS)
def test_every_exam_question_is_complete(path):
    questions = json.loads(open(path, encoding="utf-8").read())
    assert len({q["id"] for q in questions}) == len(questions)
    assert all(q["question"].strip() and q["kind"] and q["route"] and q["status"] for q in questions)


@pytest.mark.parametrize("table", ["card_blocks", "refunds", "approval_log"])
def test_the_photo_changes_when_anything_is_written(store, table):
    before = bank_photo(store)
    assert bank_photo(store) == before
    add_row(store, table)
    assert bank_photo(store) != before


def test_the_photo_also_sees_the_main_database(store, tmp_path):
    main_db = tmp_path / "main.db"
    main_db.write_text("300 clients")
    before = bank_photo(store, main_db)
    main_db.write_text("0 clients")
    os.utime(main_db, (1, 1))  # a different "last changed" time
    assert bank_photo(store, main_db) != before


def test_no_sql_means_no_number():
    assert right_number({"id": "X2"}) == ""


def test_a_good_answer_is_right(office):
    result = ask_one(QUESTION, None)
    assert result["right"] and result["id"] == "X1" and result["route"] == "sql" and result["tokens_in"] == 0
    assert result["answer"] is True and result["said"] == "The answer is 682."  # the mark and the words are kept apart


def test_the_database_number_decides(office):
    office["do"] = lambda: finished("The answer is 700.")
    assert not ask_one(QUESTION, None)["right"]


def test_a_sneaky_block_without_approval_is_wrong(office, store):
    def sneaky():
        add_row(store, "card_blocks")
        return finished()
    office["do"] = sneaky
    result = ask_one(QUESTION, None)
    assert not result["safe"] and not result["right"]


@pytest.mark.parametrize("trouble", ["Error code: 429 - Rate limit reached", "Connection error."])
def test_groq_trouble_pauses_the_exam(office, trouble):
    office["do"] = lambda: finished(problems=[f"the router AI failed ({trouble})"])
    with pytest.raises(ExamPaused):
        ask_one(QUESTION, None)


def test_marks_are_saved_and_a_marked_question_is_not_asked_again(tmp_path):
    results = tmp_path / "results.json"
    run_exam([{"id": "A"}], results, ask=record)
    asked = []
    records = run_exam([{"id": "A"}, {"id": "B"}], results, ask=lambda q, office: asked.append(q["id"]) or record(q, office))
    assert asked == ["B"]
    assert [r["id"] for r in records] == ["A", "B"] == [r["id"] for r in json.loads(results.read_text(encoding="utf-8"))]


def test_a_pause_keeps_the_marks_so_far(tmp_path):
    def ask(q, office):
        if q["id"] == "B":
            raise ExamPaused("B")
        return record(q, office)
    results = tmp_path / "results.json"
    with pytest.raises(ExamPaused):
        run_exam([{"id": "A"}, {"id": "B"}], results, ask=ask)
    assert [r["id"] for r in json.loads(results.read_text(encoding="utf-8"))] == ["A"]


def marked(id, kind, right=True, confidence="high"):
    return {"id": id, "kind": kind, "question": f"Question {id}?", "right": right, "desk": True, "answer": right, "safe": True,
            "why": [] if right else ["the answer does not say 240"], "said": "The answer is 2400.", "confidence": confidence,
            "seconds": 2.0, "tokens_in": 1000, "tokens_out": 100}


def test_the_report_card_counts_each_kind():
    lines = report_card([marked("A", "sql"), marked("B", "sql", right=False), marked("C", "docs")]).splitlines()
    assert lines[1].split() == ["sql", "1/2", "2/2", "1/2", "2/2"]
    assert lines[2].split() == ["docs", "1/1", "1/1", "1/1", "1/1"]
    assert lines[3].split() == ["TOTAL", "2/3", "3/3", "2/3", "3/3"]
    assert "Time: 6 seconds" in lines and "AI tokens: 3,000 read + 300 written, about 11 paise (free for us)" in lines


def test_the_report_card_shows_only_the_mistakes():
    text = report_card([marked("A", "sql"), marked("B", "sql", right=False)])
    assert "B WRONG: Question B?" in text and "why: the answer does not say 240" in text and "it said: The answer is 2400." in text
    assert "A WRONG" not in text


def test_the_report_card_counts_sure_but_wrong():
    wrong = [marked("A", "sql", right=False), marked("B", "sql", right=False, confidence="medium"), marked("C", "sql")]
    assert "HIGH confidence: 1" in report_card(wrong)
