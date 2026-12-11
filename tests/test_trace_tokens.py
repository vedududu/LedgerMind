"""Tests for the tokens in the trace. A fake meter: no AI is used."""

from contextlib import contextmanager

import pytest

from src.team import trace
from src.team.trace import report, steps_of, totals, watched

CASE = {"case_id": "case-1", "question": "How many loans are there?"}
DONE = {"final": {"status": "answered", "answer": "There are 682."}}


def numbers(step):
    return step["ai_calls"], step["tokens_in"], step["tokens_out"]


@pytest.fixture
def meter(monkeypatch):
    """A meter that a fake desk can turn by hand."""
    used = {"calls": 0, "in": 0, "out": 0}

    @contextmanager
    def fake_meter():
        yield used

    monkeypatch.setattr(trace, "token_meter", fake_meter)
    return used


def test_the_tokens_of_a_desk_are_noted(tmp_path, meter):
    def desk(case):
        meter.update(calls=2, **{"in": 900, "out": 80})
        return DONE

    watched("sql_desk", desk, tmp_path / "trace.db")(CASE)
    [step] = steps_of("case-1", tmp_path / "trace.db")
    assert numbers(step) == (2, 900, 80)


def test_tokens_used_before_a_crash_are_noted_too(tmp_path, meter):
    def desk(case):
        meter.update(calls=1, **{"in": 500, "out": 60})
        raise ValueError("no such table")

    with pytest.raises(ValueError):
        watched("sql_desk", desk, tmp_path / "trace.db")(CASE)
    [step] = steps_of("case-1", tmp_path / "trace.db")
    assert numbers(step) == (1, 500, 60)


def test_a_desk_without_ai_uses_nothing(tmp_path):
    watched("carry_out", lambda case: DONE, tmp_path / "trace.db")(CASE)
    [step] = steps_of("case-1", tmp_path / "trace.db")
    assert numbers(step) == (0, 0, 0)


STEPS = [
    {"case_id": "case-1", "question": "How many loans?", "desk": "supervisor", "seconds": 1.25,
     "ai_calls": 1, "tokens_in": 950, "tokens_out": 70, "what_happened": "route: sql"},
    {"case_id": "case-1", "question": "How many loans?", "desk": "sql_desk", "seconds": 8.5,
     "ai_calls": 2, "tokens_in": 4100, "tokens_out": 300, "what_happened": "answered (high): There are 682."},
]


def test_the_total_adds_up_all_desks():
    assert totals(STEPS) == {"seconds": 9.75, "ai_calls": 3, "tokens_in": 5050, "tokens_out": 370}


def test_the_report_shows_every_desk_the_total_and_the_cost(monkeypatch):
    monkeypatch.setattr(trace, "cost_in_paise", lambda tokens_in, tokens_out: tokens_in / 100 + tokens_out / 1000)
    lines = report(STEPS).splitlines()
    assert lines[0] == "case-1: How many loans?"
    assert lines[2].split() == ["desk", "seconds", "AI", "calls", "tokens", "in", "tokens", "out", "paise", "what", "happened"]
    assert lines[4].split() == ["2.", "sql_desk", "8.5", "2", "4,100", "300", "41.3", "answered", "(high):", "There", "are", "682."]
    assert lines[5].split() == ["TOTAL", "9.8", "3", "5,050", "370", "50.9"]
    assert "On our free plan it costs 0." in lines[-1]