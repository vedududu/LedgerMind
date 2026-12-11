"""Tests for the one place that talks to the AI, and its token meter. A fake Groq client: no AI is used."""

from threading import Barrier, Thread
from types import SimpleNamespace

import httpx2
import openai
import pytest

from src import llm
from src.llm import BUSY, AIBusy, ask_llm, ask_llm_tool, token_meter
from src.team.supervisor import ask_supervisor, build_supervisor_graph


@pytest.fixture
def fake_ai(monkeypatch):
    """Every call reads 100 tokens and writes 7. Returns the list of requests it got."""
    requests = []

    def create(**request):
        requests.append(request)
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=100, completion_tokens=7),
                               choices=[SimpleNamespace(message=SimpleNamespace(content="hello", tool_calls=None))])

    monkeypatch.setattr(llm, "_client", SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    return requests


def test_ask_llm_sends_the_rules_and_the_question(fake_ai):
    assert ask_llm("How are you?", system="Be polite.", json_reply=True) == "hello"
    assert fake_ai == [{
        "model": "openai/gpt-oss-120b", "temperature": 0, "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": "Be polite."}, {"role": "user", "content": "How are you?"}]}]


def test_the_meter_counts_every_kind_of_call(fake_ai):
    usage = []
    with token_meter() as used:
        ask_llm("one")
        ask_llm("two", usage_log=usage)
        ask_llm_tool("three", tools=[])
    assert used == {"calls": 3, "in": 300, "out": 21}
    assert usage == [{"in": 100, "out": 7}]  # the old list still works


def test_a_meter_only_counts_while_it_is_on(fake_ai):
    ask_llm("before")
    with token_meter() as used:
        pass
    ask_llm("after")
    assert used == {"calls": 0, "in": 0, "out": 0}


def test_a_crash_switches_the_meter_off_and_keeps_the_count(fake_ai):
    with pytest.raises(ValueError):
        with token_meter() as used:
            ask_llm("one")
            raise ValueError("the desk crashed")
    ask_llm("after")
    assert used == {"calls": 1, "in": 100, "out": 7}


def test_two_people_at_the_same_time_each_have_their_own_meter(fake_ai):
    counted, both_are_on = {}, Barrier(2)

    def person(name, questions):
        with token_meter() as used:
            both_are_on.wait(timeout=5)  # go on only when both meters are on
            for question in range(questions):
                ask_llm("hi")
            both_are_on.wait(timeout=5)
        counted[name] = used["calls"]

    people = [Thread(target=person, args=("Asha", 1)), Thread(target=person, args=("Ravi", 3))]
    for one in people:
        one.start()
    for one in people:
        one.join()
    assert counted == {"Asha": 1, "Ravi": 3}


# ---------------- when the AI cannot answer ----------------

SECRET = "org_secret123"  # Groq's own error messages name our account


def groq_says(code, kind):
    """One of Groq's error messages."""
    return kind(f"Error code: {code} - in organization {SECRET}", body=None,
                response=httpx2.Response(code, request=httpx2.Request("POST", "https://groq.test")))


@pytest.fixture
def broken_ai(monkeypatch):
    """broken_ai(error): from now on, every call to the AI ends with this error."""
    def break_it(error):
        def create(**request):
            raise error
        monkeypatch.setattr(llm, "_client", SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    return break_it


@pytest.mark.parametrize("trouble", [
    groq_says(429, openai.RateLimitError), groq_says(503, openai.InternalServerError),
    openai.APIConnectionError(request=httpx2.Request("POST", "https://groq.test")),
], ids=["over the limit", "Groq is down", "no internet"])
def test_a_busy_ai_is_reported_in_our_own_words(broken_ai, trouble):
    broken_ai(trouble)
    with pytest.raises(AIBusy) as caught:
        ask_llm("hi")
    assert str(caught.value) == BUSY


def test_a_wrong_key_is_not_called_busy_and_stays_private(broken_ai):
    broken_ai(groq_says(401, openai.AuthenticationError))
    with pytest.raises(RuntimeError) as caught:
        ask_llm("hi")
    assert not isinstance(caught.value, AIBusy)
    assert "401" in str(caught.value) and SECRET not in str(caught.value)


def test_the_tool_call_has_the_same_protection(broken_ai):
    broken_ai(groq_says(429, openai.RateLimitError))
    with pytest.raises(AIBusy):
        ask_llm_tool("Block card 7", tools=[])


def test_a_visitor_of_the_whole_office_never_sees_our_account(broken_ai):
    broken_ai(groq_says(429, openai.RateLimitError))
    case = ask_supervisor("Block card 7, stolen.", app=build_supervisor_graph())  # the real router, with a broken AI
    assert (case["final"]["status"], case["final"]["answer"]) == ("error", BUSY)
    assert case["visited"] == []  # no desk started to work on it
    assert SECRET not in str(case)
