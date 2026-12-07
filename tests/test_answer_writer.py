"""Tests for the docs agent's answer writer. A fake AI returns chosen replies, so there are no Groq calls."""

import json

import pytest

from src.docs_agent.answer_writer import NOT_SUPPORTED, RULES, build_prompt, read_answer, write_policy_answer

CHUNKS = [
    {"id": "fees_and_charges-01", "text": "Fees and Charges Policy > Statement fees\n\nweekly: ₹30.00 per statement"},
    {"id": "accounts_and_kyc-04", "text": "Accounts and KYC Policy > Statements\n\nOwners choose monthly, weekly or after_transaction."},
]
GIVEN = [chunk["id"] for chunk in CHUNKS]


def ai_reply(**boxes):
    """The JSON text a (fake) AI would send back."""
    return json.dumps(boxes)


def test_the_prompt_holds_the_question_and_every_section_with_its_id():
    prompt = build_prompt("Weekly statement fee?", CHUNKS)
    assert prompt.startswith("Question: Weekly statement fee?")
    assert "[fees_and_charges-01]\nFees and Charges Policy > Statement fees" in prompt
    assert "[accounts_and_kyc-04]" in prompt


def test_a_good_covered_answer_keeps_its_citations():
    written = read_answer(ai_reply(covered=True, answer=" ₹30.00 per weekly statement. ", used_ids=["fees_and_charges-01"]), GIVEN)
    assert written == {"covered": True, "answer": "₹30.00 per weekly statement.", "used_ids": ["fees_and_charges-01"],
                       "invented_ids": [], "problems": []}


def test_an_invented_citation_is_removed_and_reported():
    written = read_answer(ai_reply(covered=True, answer="₹30.", used_ids=["fees_and_charges-01", "fees-99"]), GIVEN)
    assert written["covered"] is True
    assert written["used_ids"] == ["fees_and_charges-01"]
    assert written["invented_ids"] == ["fees-99"]
    assert written["problems"] == ["cited a section that was not given: fees-99"]


def test_covered_with_only_invented_citations_is_not_trusted():
    written = read_answer(ai_reply(covered=True, answer="It is ₹25.", used_ids=["made-up-01"]), GIVEN)
    assert written["covered"] is False
    assert written["answer"] == NOT_SUPPORTED  # the unsupported "₹25" never reaches the employee
    assert written["used_ids"] == []
    assert "said covered but cited none of the given sections" in written["problems"]


def test_not_covered_has_no_sources():
    written = read_answer(ai_reply(covered=False, answer="The policies do not cover demat accounts.",
                                   used_ids=["accounts_and_kyc-04"]), GIVEN)
    assert written["covered"] is False
    assert written["answer"] == "The policies do not cover demat accounts."
    assert written["used_ids"] == []


@pytest.mark.parametrize("covered", ["true", "yes", 1, None])
def test_only_a_real_json_true_counts_as_covered(covered):
    written = read_answer(ai_reply(covered=covered, answer="x", used_ids=["fees_and_charges-01"]), GIVEN)
    assert written["covered"] is False


def test_one_id_sent_as_text_is_accepted():
    written = read_answer(ai_reply(covered=True, answer="₹30.", used_ids="fees_and_charges-01"), GIVEN)
    assert written["used_ids"] == ["fees_and_charges-01"]


@pytest.mark.parametrize("reply", ["not json at all", json.dumps(["a", "list"]), json.dumps({"answer": "no covered box"})])
def test_a_broken_reply_stops_with_a_clear_error(reply):
    with pytest.raises(ValueError, match="The AI's reply"):
        read_answer(reply, GIVEN)


def test_write_policy_answer_sends_the_rules_and_asks_for_json():
    calls = []

    def fake_ask(prompt, system=None, json_reply=False, usage_log=None):
        calls.append({"prompt": prompt, "system": system, "json_reply": json_reply})
        return ai_reply(covered=True, answer="₹30.00.", used_ids=["fees_and_charges-01"])

    written = write_policy_answer("Weekly statement fee?", CHUNKS, ask=fake_ask)
    assert written["covered"] is True
    assert len(calls) == 1
    assert calls[0]["system"] == RULES
    assert calls[0]["json_reply"] is True
    assert "[accounts_and_kyc-04]" in calls[0]["prompt"]


def test_no_chunks_means_no_ai_call():
    def must_not_be_called(*args, **kwargs):
        raise AssertionError("the AI was called with nothing to read")

    written = write_policy_answer("Anything?", [], ask=must_not_be_called)
    assert written["covered"] is False
    assert written["answer"] == NOT_SUPPORTED