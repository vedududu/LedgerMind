"""Tests for ask_database(): the whole chain, with a FAKE AI and a tiny database.

The fake AI lets us choose exactly what SQL "the AI" writes, including dangerous
or broken SQL, and check that every case ends with the right status.
Run them:  python -m pytest -v tests
"""

import sqlite3

from src.sql_agent import agent
from src.sql_agent.runner import QueryTimeoutError


def ai_reply(sql, clarifying_question=""):
    """A fake AI reply, shaped exactly like the dict read_reply() gives back."""
    return {"sql": sql, "explanation": "A fake answer.", "assumptions": [],
            "clarifying_question": clarifying_question}


def fake_ai(monkeypatch, sql, clarifying_question=""):
    """From now on (in this test only), 'the AI' always gives this reply, and the reviewer always agrees."""
    monkeypatch.setattr(agent, "write_sql", lambda question, usage_log=None: ai_reply(sql, clarifying_question))
    monkeypatch.setattr(agent, "review_sql", lambda question, sql, usage_log=None:
                        {"sql_does": "A fake review.", "matches": True, "problems": []})


def test_a_good_query_is_answered(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT n FROM numbers WHERE n > 3")
    result = agent.ask_database("Which numbers are bigger than 3?", db_path=numbers_db)
    assert result["status"] == "answered"
    assert result["ran_sql"].endswith("LIMIT 1000")
    assert result["table"]["n"].tolist() == [4, 5]
    assert result["review"]["matches"] is True
    assert result["confidence"] == "high"


def test_a_vague_question_is_asked_back_and_nothing_runs(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT n FROM numbers", clarifying_question="Big means more than 3, or more than 4?")
    result = agent.ask_database("Show the big numbers", db_path=numbers_db)
    assert result["status"] == "needs_clarification"
    assert result["clarifying_question"] == "Big means more than 3, or more than 4?"
    assert result["ran_sql"] is None  # even though the AI wrote SQL, asking comes first


def test_no_sql_means_refused_and_nothing_runs(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "")
    result = agent.ask_database("What is the phone number of client 1?", db_path=numbers_db)
    assert result["status"] == "refused"
    assert result["ran_sql"] is None
    assert result["table"] is None


def test_dangerous_sql_is_blocked_and_nothing_changes(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "DELETE FROM numbers")
    result = agent.ask_database("Delete everything", db_path=numbers_db)
    assert result["status"] == "blocked"
    assert "not DELETE" in result["message"]
    assert result["review"] is None  # nothing ran, so there is nothing to review
    connection = sqlite3.connect(numbers_db)
    assert connection.execute("SELECT COUNT(*) FROM numbers").fetchone()[0] == 5
    connection.close()


def test_an_sql_mistake_the_ai_cannot_fix_gives_sql_error(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT missing_column FROM numbers")
    monkeypatch.setattr(agent, "fix_sql", lambda question, failed_sql, error, usage_log=None: ai_reply(failed_sql))
    result = agent.ask_database("Show the missing column", db_path=numbers_db)
    assert result["status"] == "sql_error"
    assert "no such column" in result["message"]
    assert len(result["errors_fixed"]) == 2  # it tried to fix it twice, then stopped


def test_the_ai_fixes_its_own_mistake(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT missing_column FROM numbers")
    monkeypatch.setattr(agent, "fix_sql", lambda question, failed_sql, error, usage_log=None:
                        ai_reply("SELECT n FROM numbers WHERE n > 3"))
    result = agent.ask_database("Which numbers are bigger than 3?", db_path=numbers_db)
    assert result["status"] == "answered"
    assert result["errors_fixed"] == ["no such column: missing_column"]
    assert result["sql"] == "SELECT n FROM numbers WHERE n > 3"  # the fixed SQL is kept, not the broken one
    assert result["table"]["n"].tolist() == [4, 5]


def test_an_ai_that_gives_up_fixing_keeps_the_error(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT missing_column FROM numbers")
    monkeypatch.setattr(agent, "fix_sql", lambda question, failed_sql, error, usage_log=None: ai_reply(""))
    result = agent.ask_database("Show the missing column", db_path=numbers_db)
    assert result["status"] == "sql_error"
    assert len(result["errors_fixed"]) == 1  # it stopped after the first failed fix
    assert result["sql"] == "SELECT missing_column FROM numbers"


def test_a_query_that_takes_too_long_gives_timeout(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT n FROM numbers")

    def too_slow(sql, db_path=None):
        raise QueryTimeoutError("The query took longer than 5 seconds, so it was stopped.")

    monkeypatch.setattr(agent, "run_safely", too_slow)
    result = agent.ask_database("Show all numbers", db_path=numbers_db)
    assert result["status"] == "timeout"
    assert "longer than 5 seconds" in result["message"]
    assert result["review"] is None


def test_the_reviewer_disagreeing_gives_low_confidence(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT n FROM numbers WHERE n > 3")
    monkeypatch.setattr(agent, "review_sql", lambda question, sql, usage_log=None:
                        {"sql_does": "Shows numbers above 3.", "matches": False,
                         "problems": ["The question asked for numbers above 4."]})
    result = agent.ask_database("Which numbers are bigger than 4?", db_path=numbers_db)
    assert result["status"] == "answered"  # it still answers, but with a red stamp
    assert result["confidence"] == "low"
    assert "The reviewer noticed: The question asked for numbers above 4." in result["confidence_reasons"]