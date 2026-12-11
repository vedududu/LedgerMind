"""Tests for the router. A fake AI returns chosen replies, so there are no Groq calls."""

import json

import pytest

from src.evaluation.routing_exam import ROUTES as EXAM_ROUTES
from src.llm import AIBusy
from src.team.router import ASK_BACK, ROUTES, RULES, build_prompt, read_route, route_question

Q = "How many loans are in debt, and what happens when a payment is missed?"


def ai_reply(**boxes):
    """The JSON text a (fake) AI would send back."""
    return json.dumps(boxes)


def test_the_router_and_the_exam_use_the_same_six_routes():
    assert ROUTES == EXAM_ROUTES
    assert all(f'"{route}"' in RULES for route in ROUTES)


def test_the_prompt_holds_the_question():
    assert build_prompt("How many loans?") == "Question: How many loans?"


@pytest.mark.parametrize(
    "reply, route, sql_question, docs_question",
    [
        (ai_reply(route="sql", sql_question="a rewritten question", reason="a count"), "sql", Q, ""),  # the person's own words
        (ai_reply(route="docs", reason="a rule"), "docs", "", Q),
        (ai_reply(route="both", sql_question="How many loans are in debt?", docs_question="What happens when a payment is missed?"),
         "both", "How many loans are in debt?", "What happens when a payment is missed?"),
        (ai_reply(route="out_of_scope", reason="weather"), "out_of_scope", "", ""),
        (ai_reply(route="action", sql_question="Block card 9999.", reason="a request"), "action", "", ""),  # no desk part
        (ai_reply(route=" SQL "), "sql", Q, ""),  # spaces and capitals are forgiven
    ],
)
def test_a_good_reply_becomes_a_decision(reply, route, sql_question, docs_question):
    chosen = read_route(reply, Q)
    assert (chosen["route"], chosen["sql_question"], chosen["docs_question"]) == (route, sql_question, docs_question)
    assert chosen["problems"] == []


@pytest.mark.parametrize(
    "reply, docs_first",
    [
        (ai_reply(route="both", sql_question="How many loans are above the limit?", docs_question="What is the loan limit?",
                  docs_first=True), True),
        (ai_reply(route="both", sql_question="How many loans?", docs_question="What is the loan limit?", docs_first=False), False),
        (ai_reply(route="both", sql_question="How many loans?", docs_question="What is the loan limit?", docs_first="true"), False),
        (ai_reply(route="both", sql_question="How many loans?", docs_question="What is the loan limit?"), False),  # left out
        (ai_reply(route="sql", docs_first=True), False),  # only a "both" question has an order
    ],
)
def test_docs_first_counts_only_when_it_is_a_real_true(reply, docs_first):
    assert read_route(reply, Q)["docs_first"] is docs_first


def test_the_rules_say_what_an_action_is_and_that_a_mixed_message_is_asked_back():
    assert "DO something" in RULES
    assert 'AND asks a question, choose "clarify"' in RULES

def test_the_rules_explain_when_the_docs_desk_goes_first():
    assert '"docs_first"' in RULES


def test_clarify_keeps_the_ai_question_or_uses_the_standard_one():
    assert read_route(ai_reply(route="clarify", clarifying_question="Which account?"), Q)["clarifying_question"] == "Which account?"
    assert read_route(ai_reply(route="clarify", clarifying_question=""), Q)["clarifying_question"] == ASK_BACK


@pytest.mark.parametrize(
    "reply, problem",
    [
        ("this is not json", "not JSON"),
        ('["sql"]', "not JSON"),  # JSON, but a list instead of an object
        (ai_reply(route="actions"), "unknown route 'actions'"),
        (ai_reply(reason="forgot the route"), "unknown route ''"),
    ],
)
def test_a_bad_reply_falls_back_to_both_desks_with_the_whole_question(reply, problem):
    chosen = read_route(reply, Q)
    assert (chosen["route"], chosen["sql_question"], chosen["docs_question"]) == ("both", Q, Q)
    assert chosen["docs_first"] is False  # a guess never changes the usual order
    assert problem in chosen["problems"][0]


def test_both_without_a_part_for_each_desk_sends_the_whole_question_to_both():
    chosen = read_route(ai_reply(route="both", sql_question="How many loans are in debt?", docs_question=""), Q)
    assert (chosen["sql_question"], chosen["docs_question"]) == (Q, Q)
    assert "without a part for each desk" in chosen["problems"][0]


def test_route_question_asks_the_ai_with_the_rules_and_counts_tokens():
    calls = []

    def fake_ask(prompt, system=None, json_reply=False, usage_log=None):
        calls.append((prompt, system, json_reply))
        usage_log.append({"in": 400, "out": 50})
        return ai_reply(route="sql", reason="a count")

    usage = []
    chosen = route_question("How many loans?", ask=fake_ask, usage_log=usage)
    assert chosen["route"] == "sql"
    assert calls == [("Question: How many loans?", RULES, True)]
    assert usage == [{"in": 400, "out": 50}]


def test_an_empty_question_is_sent_back_without_an_ai_call():
    def no_ai(*args, **kwargs):
        raise AssertionError("the AI must not be called")

    chosen = route_question("   ", ask=no_ai)
    assert (chosen["route"], chosen["clarifying_question"]) == ("clarify", ASK_BACK)


def test_a_crashed_ai_falls_back_to_both_desks():
    def broken_ai(*args, **kwargs):
        raise TimeoutError("Groq did not answer")

    chosen = route_question(Q, ask=broken_ai)
    assert (chosen["route"], chosen["sql_question"], chosen["docs_question"]) == ("both", Q, Q)
    assert "Groq did not answer" in chosen["problems"][0]


def test_a_busy_ai_does_not_send_the_question_to_the_desks():
    def busy_ai(*args, **kwargs):
        raise AIBusy("busy")

    with pytest.raises(AIBusy):  # a guess would be dangerous: "block card 7" is not a question for the policies desk
        route_question(Q, ask=busy_ai)
