"""Tests for the SQL writer and the AI connection.

They use a FAKE AI (a tiny function that always gives the same reply), so they need
no Groq key, no internet and no big database, and they cost no free requests.
Run them:  python -m pytest -v tests
"""

import pytest

from src import llm
from src.sql_agent import sql_writer


def test_rules_fix_today_to_the_bank_date():
    assert "Today is 2027-01-01" in sql_writer.RULES
    assert "Never use date('now')" in sql_writer.RULES


def test_read_reply_unpacks_a_good_reply():
    reply = """{"sql": "   SELECT COUNT(*) FROM loans   ", "explanation": "Counts the loans.",
                "assumptions": [" All loans are counted. "], "clarifying_question": ""}"""
    assert sql_writer.read_reply(reply) == {
        "sql": "SELECT COUNT(*) FROM loans",
        "explanation": "Counts the loans.",
        "assumptions": ["All loans are counted."],
        "clarifying_question": "",
    }


def test_read_reply_fills_in_missing_assumptions_and_question():
    result = sql_writer.read_reply('{"sql": "SELECT 1", "explanation": "One."}')
    assert result["assumptions"] == []
    assert result["clarifying_question"] == ""


def test_read_reply_keeps_a_clarifying_question():
    reply = """{"sql": "", "explanation": "Best is vague.", "assumptions": "Best means richest.",
                "clarifying_question": "  Best by balance or by number of transactions?  "}"""
    result = sql_writer.read_reply(reply)
    assert result["sql"] == ""
    assert result["assumptions"] == ["Best means richest."]
    assert result["clarifying_question"] == "Best by balance or by number of transactions?"


def test_read_reply_turns_a_missing_query_into_empty_text():
    reply = '{"sql": null, "explanation": "There are no phone numbers in the database."}'
    assert sql_writer.read_reply(reply)["sql"] == ""


def test_read_reply_rejects_text_that_is_not_json():
    with pytest.raises(ValueError, match="not JSON"):
        sql_writer.read_reply("Sure! Here is your query: SELECT * FROM loans")


def test_read_reply_rejects_json_without_both_keys():
    with pytest.raises(ValueError, match="missing"):
        sql_writer.read_reply('{"query": "SELECT * FROM loans"}')


def test_write_sql_sends_rules_schema_and_question(monkeypatch):
    sent = {}

    def fake_ask_llm(prompt, system=None, json_reply=False, usage_log=None):
        sent.update(prompt=prompt, system=system, json_reply=json_reply)
        return '{"sql": "SELECT COUNT(*) FROM loans", "explanation": "Counts the loans."}'

    monkeypatch.setattr(sql_writer, "ask_llm", fake_ask_llm)
    monkeypatch.setattr(sql_writer, "get_schema_text", lambda: "TABLE loans (2 rows)")

    result = sql_writer.write_sql("How many loans are there?")

    assert result["sql"] == "SELECT COUNT(*) FROM loans"
    assert result["explanation"] == "Counts the loans."
    assert sent["prompt"] == "How many loans are there?"
    assert sent["system"].startswith(sql_writer.RULES)
    assert sent["system"].endswith("TABLE loans (2 rows)")
    assert sent["json_reply"] is True


def test_missing_groq_key_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_client", None)
    with pytest.raises(RuntimeError, match="Put it in the .env file"):
        llm.get_client()


def test_fix_sql_shows_the_ai_its_sql_and_the_error(monkeypatch):
    sent = {}

    def fake_ask_llm(prompt, system=None, json_reply=False, usage_log=None):
        sent.update(prompt=prompt, system=system)
        return '{"sql": "SELECT SUM(amount) FROM loans", "explanation": "Adds up all loans."}'

    monkeypatch.setattr(sql_writer, "ask_llm", fake_ask_llm)
    monkeypatch.setattr(sql_writer, "get_schema_text", lambda: "TABLE loans (2 rows)")

    result = sql_writer.fix_sql("What is the total of all loans?", "SELECT SUM(loan_amount) FROM loans",
                                "no such column: loan_amount")

    assert result["sql"] == "SELECT SUM(amount) FROM loans"
    assert "What is the total of all loans?" in sent["prompt"]
    assert "SELECT SUM(loan_amount) FROM loans" in sent["prompt"]
    assert "no such column: loan_amount" in sent["prompt"]
    assert sent["system"].startswith(sql_writer.RULES)  # same rules and schema as write_sql

