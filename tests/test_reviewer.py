"""Tests for the reviewer, with a FAKE AI (no key, no internet, no database)."""

import pytest

from src.sql_agent import reviewer


def test_read_review_unpacks_a_good_reply():
    reply = '{"sql_does": " Counts loans. ", "matches": false, "problems": ["Wrong status."]}'
    assert reviewer.read_review(reply) == {
        "sql_does": "Counts loans.",
        "matches": False,
        "problems": ["Wrong status."],
    }


def test_read_review_turns_one_problem_into_a_list():
    reply = '{"sql_does": "Counts loans.", "matches": false, "problems": "Wrong status."}'
    assert reviewer.read_review(reply)["problems"] == ["Wrong status."]


@pytest.mark.parametrize("reply", [
    "It looks fine to me!",                   # not JSON at all
    '{"sql_does": "Counts loans."}',          # no "matches"
    '{"matches": "yes", "problems": []}',     # "matches" is text, not true/false
])
def test_read_review_rejects_a_bad_reply(reply):
    with pytest.raises(ValueError):
        reviewer.read_review(reply)


def test_review_sql_sends_question_and_sql_but_no_schema(monkeypatch):
    sent = {}

    def fake_ask_llm(prompt, system=None, json_reply=False, usage_log=None):
        sent.update(prompt=prompt, system=system, json_reply=json_reply)
        return '{"sql_does": "Counts loans.", "matches": true, "problems": []}'

    monkeypatch.setattr(reviewer, "ask_llm", fake_ask_llm)
    result = reviewer.review_sql("How many loans?", "SELECT COUNT(*) FROM loans")

    assert result["matches"] is True
    assert "How many loans?" in sent["prompt"]
    assert "SELECT COUNT(*) FROM loans" in sent["prompt"]
    assert sent["system"] == reviewer.REVIEW_RULES  # only the review rules: no database description
    assert sent["json_reply"] is True