"""Tests for the token meter. A fake Groq client: no AI is used."""

from threading import Barrier, Thread
from types import SimpleNamespace

import pytest

from src import llm
from src.llm import ask_llm, ask_llm_tool, token_meter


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