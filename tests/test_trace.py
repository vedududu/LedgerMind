"""Tests for the trace: the guard notes one row for each desk, and never gets in the way."""

import pytest
from langgraph.errors import GraphInterrupt

from src.team import trace
from src.team.trace import describe, steps_of, watched

CASE = {"case_id": "case-1", "question": "How many loans are there?"}
DONE = {"final": {"status": "done", "answer": "Card 7 is now blocked."}}


def rows(trace_db, case_id="case-1"):
    return [(step["desk"], step["what_happened"]) for step in steps_of(case_id, trace_db)]


def test_the_desk_works_as_before_and_one_row_is_noted(tmp_path, monkeypatch):
    clock = iter([100.0, 102.5])  # the watch at the start and at the end
    monkeypatch.setattr(trace.time, "perf_counter", lambda: next(clock))
    seen = []

    def desk(case):
        seen.append(case)
        return DONE

    assert watched("carry_out", desk, tmp_path / "trace.db")(CASE) is DONE
    assert seen == [CASE]  # the desk got the case once
    [step] = steps_of("case-1", tmp_path / "trace.db")
    assert (step["case_id"], step["question"], step["desk"]) == ("case-1", "How many loans are there?", "carry_out")
    assert step["seconds"] == 2.5
    assert step["what_happened"] == "done: Card 7 is now blocked."


def stop(error):
    def desk(case):
        raise error
    return desk


def test_a_pause_is_noted_and_still_pauses(tmp_path):
    with pytest.raises(GraphInterrupt):
        watched("approval", stop(GraphInterrupt()), tmp_path / "trace.db")(CASE)
    assert rows(tmp_path / "trace.db") == [("approval", "paused: waiting for a person")]


def test_a_crash_is_noted_and_not_hidden(tmp_path):
    with pytest.raises(ValueError):
        watched("sql_desk", stop(ValueError("no such table")), tmp_path / "trace.db")(CASE)
    assert rows(tmp_path / "trace.db") == [("sql_desk", "crashed: no such table")]


@pytest.mark.parametrize("folder, update", [("missing", DONE), ("", {"surprise": 1}), ("", {"decision": None})])
def test_a_guard_whose_pen_breaks_does_not_stop_the_desk(tmp_path, capsys, folder, update):
    trace_db = tmp_path / folder / "trace.db"  # a file in a missing folder cannot be written; a strange update cannot be described
    assert watched("carry_out", lambda case: update, trace_db)(CASE) is update
    assert "could not note carry_out" in capsys.readouterr().err
    assert steps_of("case-1", trace_db) == []


def slip(status, confidence=None):
    return {"slips": [{"status": status, "confidence": confidence, "answer": "There are 682."}]}


def approval(decided, problem=""):
    return {"approval": decided, "approval_problem": problem}


@pytest.mark.parametrize("update, line", [
    ({"decision": {"route": "sql"}}, "route: sql"),
    ({"decision": {"route": "both", "docs_first": True}}, "route: both, docs first"),
    ({"decision": {"route": "both", "docs_first": False}}, "route: both"),
    (slip("answered", "high"), "answered (high): There are 682."),
    (slip("cannot_answer"), "cannot_answer: There are 682."),
    (approval({"decision": "approved", "staff_name": "Priya"}), "approved by Priya"),
    (approval(None, "The reason is missing."), "unclear: The reason is missing."),
    (DONE, "done: Card 7 is now blocked."),
])
def test_each_desk_is_described_in_one_line(update, line):
    assert describe(update) == line


def test_the_newest_case_is_shown_when_no_id_is_given(tmp_path):
    trace_db = tmp_path / "trace.db"
    for case_id, desk in [("case-1", "supervisor"), ("case-2", "supervisor"), ("case-1", "sql_desk"), ("case-2", "combine")]:
        watched(desk, lambda case: DONE, trace_db)({**CASE, "case_id": case_id})
    assert [step["desk"] for step in steps_of(trace_db=trace_db)] == ["supervisor", "combine"]  # case-2 worked last
    assert [step["desk"] for step in steps_of("case-1", trace_db)] == ["supervisor", "sql_desk"]
    assert steps_of("case-9", trace_db) == []


def test_looking_for_a_trace_never_creates_a_file(tmp_path):
    assert steps_of(trace_db=tmp_path / "trace.db") == []
    assert list(tmp_path.iterdir()) == []