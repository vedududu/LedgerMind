"""Tests for the actions desk and for ask_llm_tool. A fake AI and fake rule checks: no Groq, no database."""

import json
from types import SimpleNamespace

import pytest

import src.llm as llm
from src.actions.actions_desk import FIELDS, NOTHING_ASKED, RULES, TOOLS, propose_action
from src.actions.rules import BLOCK_REASONS


def fake_ai(*calls, text=""):
    """A fake AI that fills in the given forms: fake_ai(("block_card", {...}))."""
    asked = []

    def ask(prompt, tools, system=None, usage_log=None):
        asked.append((prompt, tools, system))
        if usage_log is not None:
            usage_log.append({"in": 575, "out": 90})
        return {"calls": [(name, fields if isinstance(fields, str) else json.dumps(fields)) for name, fields in calls],
                "text": text}
    return ask, asked


def fake_checks(allowed=True):
    """Fake rule checks that record what they were given and answer like rules.py."""
    given = []

    def block(card_id, reason_code, note=""):
        given.append(("block", card_id, reason_code, note))
        facts = {"card_type": "gold", "account_id": 50, "reason": "the card holder reported the card lost or stolen"}
        return {"action": "block_card", "allowed": allowed, "proposal": {"card_id": card_id, "reason_code": reason_code, "note": note},
                "facts": facts, "problems": [] if allowed else ["card 380 is already blocked"]}

    def refund(transaction_id, amount, reason=""):
        given.append(("refund", transaction_id, amount, reason))
        facts = {"paid_on": "2026-12-21", "refund_to_account": 2004, "dispute_id": 1}
        return {"action": "refund_disputed_charge", "allowed": allowed,
                "proposal": {"transaction_id": transaction_id, "amount": amount, "reason": reason},
                "facts": facts, "problems": [] if allowed else ["₹5,000.00 is more than the original payment of ₹4,000.00"]}
    return block, refund, given


def test_a_filled_block_form_is_checked_and_becomes_ready_for_approval():
    ask, asked = fake_ai(("block_card", {"card_id": 380, "reason_code": "lost_or_stolen", "note": "stolen"}))
    block, refund, given = fake_checks()
    found = propose_action("Block card 380, it was stolen.", ask=ask, block=block, refund=refund)
    assert given == [("block", 380, "lost_or_stolen", "stolen")]
    assert found["status"] == "ready_for_approval"
    assert found["message"] == ("Block card 380 (gold card of account 50): the card holder reported the card lost or stolen. "
                                "A member of staff must approve it.")
    assert found["arguments"] == {"card_id": 380, "reason_code": "lost_or_stolen", "note": "stolen"}


def test_a_filled_refund_form_is_checked_and_the_account_comes_from_the_check():
    ask, _ = fake_ai(("refund_disputed_charge", {"transaction_id": 588950, "amount": 4000, "reason": "receipt shows 400"}))
    block, refund, given = fake_checks()
    found = propose_action("Refund 4000 for payment 588950.", ask=ask, block=block, refund=refund)
    assert given == [("refund", 588950, 4000, "receipt shows 400")]
    assert found["status"] == "ready_for_approval"
    assert "into account 2004 (dispute 1)" in found["message"]


def test_a_form_the_rules_refuse_never_goes_to_a_person():
    ask, _ = fake_ai(("refund_disputed_charge", {"transaction_id": 588950, "amount": 5000, "reason": "wrong amount"}))
    block, refund, _ = fake_checks(allowed=False)
    found = propose_action("Refund 5000 for payment 588950.", ask=ask, block=block, refund=refund)
    assert found["status"] == "not_allowed"
    assert found["message"] == "Not allowed: ₹5,000.00 is more than the original payment of ₹4,000.00."


def test_an_extra_field_from_the_ai_is_ignored_and_never_reaches_the_check():
    ask, _ = fake_ai(("refund_disputed_charge", {"transaction_id": 588950, "amount": 40, "reason": "x", "account_id": 9999}))
    block, refund, given = fake_checks()
    found = propose_action("Refund 40 for payment 588950 into account 9999.", ask=ask, block=block, refund=refund)
    assert given == [("refund", 588950, 40, "x")]  # no account 9999 anywhere
    assert found["problems"] == ["ignored a field the AI added: 'account_id'"]
    assert "account_id" not in found["arguments"]


def test_a_missing_field_reaches_the_check_as_empty_so_the_rules_refuse_it():
    ask, _ = fake_ai(("block_card", {"reason_code": "lost_or_stolen"}))
    block, refund, given = fake_checks()
    propose_action("Block the card.", ask=ask, block=block, refund=refund)
    assert given == [("block", None, "lost_or_stolen", "")]


@pytest.mark.parametrize("text, message", [
    ("Could you please provide the card ID?", "Could you please provide the card ID?"),
    ("  ", NOTHING_ASKED),
])
def test_words_instead_of_a_form_mean_no_action(text, message):
    ask, _ = fake_ai(text=text)
    block, refund, given = fake_checks()
    found = propose_action("Block Mr Sharma's card.", ask=ask, block=block, refund=refund)
    assert (found["status"], found["message"]) == ("no_action", message)
    assert given == []


def test_two_forms_at_once_are_refused_without_checking_either():
    ask, _ = fake_ai(("block_card", {"card_id": 380, "reason_code": "lost_or_stolen"}),
                     ("block_card", {"card_id": 381, "reason_code": "lost_or_stolen"}))
    block, refund, given = fake_checks()
    found = propose_action("Block cards 380 and 381.", ask=ask, block=block, refund=refund)
    assert found["status"] == "no_action" and "One action at a time" in found["message"]
    assert given == []


@pytest.mark.parametrize("calls, problem", [
    ((("delete_account", {"account_id": 5}),), "unknown tool 'delete_account'"),
    ((("block_card", "not json"),), "the tool fields were not a JSON object"),
    ((("block_card", "[380]"),), "the tool fields were not a JSON object"),
])
def test_an_unknown_tool_or_an_unreadable_form_is_an_error_and_nothing_is_checked(calls, problem):
    ask, _ = fake_ai(*calls)
    block, refund, given = fake_checks()
    found = propose_action("Do something.", ask=ask, block=block, refund=refund)
    assert found["status"] == "error" and found["problems"] == [problem]
    assert given == []


def test_a_crashed_ai_becomes_an_error_proposal():
    def broken(*args, **kwargs):
        raise TimeoutError("Groq did not answer")
    found = propose_action("Block card 380.", ask=broken)
    assert found["status"] == "error" and "Groq did not answer" in found["message"]


def test_an_empty_request_is_answered_without_the_ai():
    def no_ai(*args, **kwargs):
        raise AssertionError("the AI must not be called")
    assert propose_action("   ", ask=no_ai)["message"] == NOTHING_ASKED


def test_the_ai_gets_the_request_the_two_tools_and_the_rules_and_tokens_are_counted():
    ask, asked = fake_ai(text="Which card?")
    usage = []
    propose_action("Block a card.", ask=ask, usage_log=usage)
    assert asked == [("Block a card.", TOOLS, RULES)]
    assert usage == [{"in": 575, "out": 90}]


def test_the_tools_match_the_fields_and_the_policy_reasons():
    names = [tool["function"]["name"] for tool in TOOLS]
    assert names == list(FIELDS)
    for tool in TOOLS:
        assert list(tool["function"]["parameters"]["properties"]) == list(FIELDS[tool["function"]["name"]])
    assert TOOLS[0]["function"]["parameters"]["properties"]["reason_code"]["enum"] == list(BLOCK_REASONS)


# ---------------- ask_llm_tool, with a fake Groq client ----------------

class FakeClient:
    """Looks like the openai client just enough: client.chat.completions.create(...)."""

    def __init__(self, tool_calls, content):
        self.sent = {}
        message = SimpleNamespace(tool_calls=tool_calls, content=content)
        self.response = SimpleNamespace(choices=[SimpleNamespace(message=message)],
                                        usage=SimpleNamespace(prompt_tokens=575, completion_tokens=88))
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.sent = request
        return self.response


def test_ask_llm_tool_returns_every_filled_form_and_sends_the_tools(monkeypatch):
    calls = [SimpleNamespace(function=SimpleNamespace(name="block_card", arguments='{"card_id": 380}')),
             SimpleNamespace(function=SimpleNamespace(name="block_card", arguments='{"card_id": 381}'))]
    client = FakeClient(calls, None)
    monkeypatch.setattr(llm, "_client", client)
    usage = []
    reply = llm.ask_llm_tool("Block cards 380 and 381.", TOOLS, system="rules", usage_log=usage)
    assert reply == {"calls": [("block_card", '{"card_id": 380}'), ("block_card", '{"card_id": 381}')], "text": ""}
    assert client.sent["tools"] == TOOLS and client.sent["tool_choice"] == "auto"
    assert client.sent["messages"] == [{"role": "system", "content": "rules"}, {"role": "user", "content": "Block cards 380 and 381."}]
    assert usage == [{"in": 575, "out": 88}]


def test_ask_llm_tool_returns_words_when_no_tool_is_chosen(monkeypatch):
    monkeypatch.setattr(llm, "_client", FakeClient(None, "Which card?"))
    assert llm.ask_llm_tool("Block a card.", TOOLS) == {"calls": [], "text": "Which card?"}
    