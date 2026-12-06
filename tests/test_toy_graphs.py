"""Tests for the LangGraph toys (no AI, no database, no internet)."""

from typing import TypedDict

import pytest
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from src.learn.toy_graphs import (
    MAX_TRIES,
    build_approval_graph,
    build_branching_graph,
    build_first_graph,
    build_loop_graph,
    desks_visited,
)


# --- Step 1.2: the first graph -------------------------------------------------
def test_first_graph_cleans_the_question_and_passes_it_on():
    final = build_first_graph().invoke({"question": "  How many LOANS   are there? "})
    assert final["cleaned"] == "how many loans are there?"
    assert final["answer"] == "Desk 2 received: 'how many loans are there?'"


def test_first_graph_visits_both_desks_in_order():
    app = build_first_graph()
    assert desks_visited(app, {"question": "hi"}) == ["clean_question", "write_answer"]


# --- Step 1.3: branching ---------------------------------------------------------
@pytest.mark.parametrize(
    "question, route, desk",
    [
        ("How many loans does the bank have?", "records", "records_clerk"),
        ("Is a gold card allowed for a 15-year-old?", "rules", "rules_clerk"),
        ("Good morning!", "unsure", "ask_back"),
    ],
)
def test_branching_sends_each_question_to_the_right_desk(question, route, desk):
    app = build_branching_graph()
    final = app.invoke({"question": question})
    assert final["route"] == route
    assert desks_visited(app, {"question": question}) == ["route_question", desk]


def test_clue_words_can_be_fooled():
    """Known weakness, kept on purpose: 'fee' wins over 'how many'. This is why B3 uses AI to route."""
    final = build_branching_graph().invoke({"question": "How many clients paid a fee last month?"})
    assert final["route"] == "rules"


# --- Step 1.4: the loop with a safety limit -------------------------------------
def run_loop(good_on_try):
    return build_loop_graph().invoke({"question": "What is the gold card limit?", "good_on_try": good_on_try})


def test_loop_stops_at_once_when_the_first_draft_is_good():
    final = run_loop(1)
    assert final["tries"] == 1
    assert final["approved"] is True
    assert "source:" in final["draft"]


def test_loop_tries_again_and_history_keeps_every_line():
    final = run_loop(2)
    assert final["tries"] == 2
    assert final["approved"] is True
    assert final["history"] == [
        "try 1: wrote 'Answer v1 (no source)'",
        "try 1: check failed (no source)",
        "try 2: wrote 'Answer v2 (source: Cards Policy > Payment limits)'",
        "try 2: check passed",
    ]


def test_loop_gives_up_politely_after_max_tries():
    app = build_loop_graph()
    start = {"question": "What is the gold card limit?", "good_on_try": 0}
    final = app.invoke(start)
    assert final["tries"] == MAX_TRIES == 3
    assert final["draft"].startswith("Sorry")
    assert final["history"][-1] == "gave up after 3 tries"
    assert desks_visited(app, start) == ["write_draft", "check_draft"] * 3 + ["give_up"]


def test_recursion_limit_is_the_emergency_brake():
    with pytest.raises(GraphRecursionError):
        build_loop_graph().invoke({"question": "q", "good_on_try": 0}, {"recursion_limit": 4})


# --- Step 1.5: pause and resume -------------------------------------------------
def start_case(app, case_id):
    config = {"configurable": {"thread_id": case_id}}
    paused = app.invoke({"request": "customer says the card was stolen"}, config)
    return config, paused


def test_approval_graph_pauses_before_doing_anything():
    app = build_approval_graph()
    config, paused = start_case(app, "case-1")
    assert paused["__interrupt__"][0].value["question"] == "Approve this action?"
    assert app.get_state(config).next == ("ask_human",)
    assert "result" not in paused  # nothing was done yet


@pytest.mark.parametrize(
    "answer, expected_start",
    [
        ("approve", "DONE"),
        ("reject", "CANCELLED"),
        ("yes please", "CANCELLED"),  # unclear answers must never count as yes
        ("Approve", "CANCELLED"),
    ],
)
def test_only_the_exact_word_approve_lets_the_action_happen(answer, expected_start):
    app = build_approval_graph()
    config, _ = start_case(app, "case-1")
    final = app.invoke(Command(resume=answer), config)
    assert final["result"].startswith(expected_start)
    assert app.get_state(config).next == ()  # finished, nothing left waiting


def test_each_thread_id_keeps_its_own_case():
    app = build_approval_graph()
    config_a = {"configurable": {"thread_id": "case-A"}}
    config_b = {"configurable": {"thread_id": "case-B"}}
    app.invoke({"request": "stolen"}, config_a)
    app.invoke({"request": "lost at a mall"}, config_b)
    final_b = app.invoke(Command(resume="reject"), config_b)
    assert final_b["result"].startswith("CANCELLED")
    assert app.get_state(config_a).next == ("ask_human",)  # case A is still waiting
    final_a = app.invoke(Command(resume="approve"), config_a)
    assert final_a["result"] == "DONE: block card 1234 (reason: stolen)"


# --- The drawing ----------------------------------------------------------------
def test_loop_diagram_shows_the_way_back():
    drawing = build_loop_graph().get_graph().draw_mermaid()
    lines = [line.strip() for line in drawing.splitlines()]
    assert any(line.startswith("check_draft") and line.endswith("-> write_draft;") for line in lines)


# --- A LangGraph trap worth knowing ---------------------------------------------
def test_a_misspelled_key_is_silently_ignored():
    """A desk that returns 'answr' instead of 'answer' does not crash: the answer just never arrives.
    This is why our tests always check the FINAL case file, not only that the graph ran."""

    class Case(TypedDict):
        question: str
        answer: str

    graph = StateGraph(Case)
    graph.add_node("typo_desk", lambda state: {"answr": "hello"})
    graph.add_edge(START, "typo_desk")
    graph.add_edge("typo_desk", END)
    final = graph.compile().invoke({"question": "hi"})
    assert final == {"question": "hi"}  # no error, and no answer either