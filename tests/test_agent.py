"""Tests for ask_database(): the whole chain, with a FAKE AI and a tiny database.

The fake AI lets us choose exactly what SQL "the AI" writes, including dangerous
or broken SQL, and check that every case ends with the right status.
Run them:  python -m pytest -v tests
"""

import sqlite3

from src.sql_agent import agent


def fake_ai(monkeypatch, sql):
    """From now on (in this test only), 'the AI' always writes this SQL."""
    monkeypatch.setattr(agent, "write_sql", lambda question, usage_log=None: {"sql": sql, "explanation": "A fake answer."})


def test_a_good_query_is_answered(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT n FROM numbers WHERE n > 3")
    result = agent.ask_database("Which numbers are bigger than 3?", db_path=numbers_db)
    assert result["status"] == "answered"
    assert result["ran_sql"].endswith("LIMIT 1000")
    assert result["table"]["n"].tolist() == [4, 5]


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
    connection = sqlite3.connect(numbers_db)
    assert connection.execute("SELECT COUNT(*) FROM numbers").fetchone()[0] == 5
    connection.close()


def test_an_sql_mistake_gives_sql_error(monkeypatch, numbers_db):
    fake_ai(monkeypatch, "SELECT missing_column FROM numbers")
    result = agent.ask_database("Show the missing column", db_path=numbers_db)
    assert result["status"] == "sql_error"
    assert "no such column" in result["message"]