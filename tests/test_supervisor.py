"""Tests for the supervisor graph. A fake router and fake workers: no database, no search models, no Groq."""

import json
import threading
from functools import partial

import pytest

from src.actions.actions_desk import proposal
from src.team.combiner import NOT_ANSWERED, OUT_OF_SCOPE, combine
from src.team.reply import make_reply
from src.team.router import decision
from src.team.supervisor import MAX_STEPS, TOO_MANY_STEPS, ask_supervisor, build_supervisor_graph

Q = "How many loans are in debt, and what happens when a payment is missed?"


def fake_router(chosen):
    """A router that always makes the given decision."""
    return lambda question: chosen


def fake_desks(sql_status="answered", docs_status="answered"):
    """Two fake workers that reply with the given status and write down every question they get."""
    asked = []

    def slip(agent, question, status):
        asked.append((agent, question))
        if status == "answered":
            return make_reply(agent, question, "answered", f"{agent} answer to: {question}", "high", [f"{agent} source"])
        return make_reply(agent, question, status, f"{agent} says {status}")

    return partial(slip, "sql", status=sql_status), partial(slip, "docs", status=docs_status), asked


def no_ai(*args, **kwargs):
    raise AssertionError("the AI must not be called")


def fake_join(prompt, system=None, json_reply=False, usage_log=None):
    return json.dumps({"answer": "Both parts answered."})


def run(chosen, sql_status="answered", docs_status="answered", ask=no_ai, max_steps=MAX_STEPS):
    sql, docs, asked = fake_desks(sql_status, docs_status)
    app = build_supervisor_graph(route=fake_router(chosen), sql=sql, docs=docs, combine_slips=partial(combine, ask=ask))
    return ask_supervisor(Q, app=app, max_steps=max_steps), asked


@pytest.mark.parametrize("route, desks", [("sql", ["sql"]), ("docs", ["docs"])])
def test_a_one_desk_question_visits_only_that_desk(route, desks):
    case, asked = run(decision(route, sql_question=Q if route == "sql" else "", docs_question=Q if route == "docs" else ""))
    assert case["visited"] == desks
    assert asked == [(desks[0], Q)]
    assert (case["final"]["status"], case["final"]["answer"]) == ("answered", f"{desks[0]} answer to: {Q}")


@pytest.mark.parametrize(
    "chosen, status, answer",
    [
        (decision("clarify", clarifying_question="Which account?"), "needs_clarification", "Which account?"),
        (decision("out_of_scope"), "cannot_answer", OUT_OF_SCOPE),
    ],
)
def test_clarify_and_out_of_scope_ask_no_desk(chosen, status, answer):
    case, asked = run(chosen)
    assert (case["visited"], asked) == ([], [])
    assert (case["final"]["status"], case["final"]["answer"]) == (status, answer)


def test_a_both_question_sends_each_desk_its_own_part_then_joins_the_answers():
    case, asked = run(decision("both", "How many loans are in debt?", "What happens when a payment is missed?"), ask=fake_join)
    assert sorted(asked) == [("docs", "What happens when a payment is missed?"), ("sql", "How many loans are in debt?")]
    assert sorted(case["visited"]) == ["docs", "sql"]  # sorted: they work at the same time, so either may be first
    assert (case["final"]["answer"], case["final"]["sources"]) == ("Both parts answered.", ["sql source", "docs source"])


def test_a_both_question_lets_the_two_desks_work_at_the_same_time():
    handshake = threading.Barrier(2, timeout=5)  # each desk waits here for the other one: alone, it gives up after 5 seconds

    def desk(agent, question):
        handshake.wait()
        return make_reply(agent, question, "answered", f"{agent} answer", "high", [f"{agent} source"])

    app = build_supervisor_graph(route=fake_router(decision("both", "part 1", "part 2")), sql=partial(desk, "sql"),
                                 docs=partial(desk, "docs"), combine_slips=partial(combine, ask=fake_join))
    assert ask_supervisor(Q, app=app)["final"]["answer"] == "Both parts answered."


def test_two_desks_at_once_are_joined_only_once():
    joins = []

    def join(*args, **kwargs):
        joins.append(args)
        return fake_join(*args, **kwargs)

    run(decision("both", "part 1", "part 2"), ask=join)
    assert len(joins) == 1


def test_docs_first_asks_the_rules_desk_first_and_gives_its_rule_to_the_sql_desk():
    chosen = decision("both", "How many loans are above the limit?", "What is the loan limit?", docs_first=True)
    case, asked = run(chosen, ask=fake_join)
    rule = "docs answer to: What is the loan limit?"
    assert asked == [("docs", "What is the loan limit?"),
                     ("sql", f"How many loans are above the limit? Use this rule from the bank's policies: {rule}")]
    assert case["visited"] == ["docs", "sql"]
    assert case["final"]["answer"] == "Both parts answered."


@pytest.mark.parametrize("status", ["cannot_answer", "error"])
def test_docs_first_without_a_rule_never_asks_the_sql_desk(status):
    chosen = decision("both", "How many loans are above the limit?", "What is the loan limit?", docs_first=True)
    case, asked = run(chosen, docs_status=status)
    assert (case["visited"], asked) == (["docs"], [("docs", "What is the loan limit?")])  # no rule -> no count
    assert case["final"]["status"] == status


def test_a_wrong_desk_gets_a_second_opinion_from_the_other_desk():
    case, asked = run(decision("docs", docs_question=Q), docs_status="cannot_answer")  # the router guessed wrong
    assert case["visited"] == ["docs", "sql"]
    assert asked == [("docs", Q), ("sql", Q)]  # the second desk gets the person's own question
    assert (case["final"]["status"], case["final"]["answer"]) == ("answered", f"sql answer to: {Q}")


def test_the_second_opinion_happens_only_once():
    case, _ = run(decision("sql", sql_question=Q), sql_status="cannot_answer", docs_status="cannot_answer")
    assert case["visited"] == ["sql", "docs"]
    assert (case["final"]["status"], case["final"]["answer"]) == ("cannot_answer", NOT_ANSWERED)


@pytest.mark.parametrize("status", ["error", "needs_clarification"])
def test_no_second_opinion_after_an_error_or_a_question_back(status):
    case, _ = run(decision("sql", sql_question=Q), sql_status=status)
    assert case["visited"] == ["sql"]
    assert case["final"]["status"] == status


def test_the_emergency_brake_stops_a_run_that_takes_too_many_steps():
    longest = decision("both", "part 1", "part 2", docs_first=True)
    case, _ = run(longest, ask=fake_join)  # the longest real run (4 nodes, one after the other) fits under MAX_STEPS...
    assert (case["visited"], case["final"]["status"]) == (["docs", "sql"], "answered")
    stopped, _ = run(longest, ask=fake_join, max_steps=4)  # ...but not under a limit of 4
    assert (stopped["final"]["status"], stopped["final"]["answer"]) == ("error", TOO_MANY_STEPS)
    assert MAX_STEPS <= 10


def test_the_diagram_shows_the_choices():
    sql, docs, _ = fake_desks()
    diagram = build_supervisor_graph(route=fake_router(decision("sql")), sql=sql, docs=docs).get_graph().draw_mermaid()
    for arrow in ["__start__ --> supervisor", "supervisor -.-> sql_desk", "supervisor -.-> docs_desk",
                  "supervisor -.-> combine", "sql_desk -.-> docs_desk", "docs_desk -.-> sql_desk", "combine --> __end__"]:
        assert arrow in diagram


def news_from(app, question=Q):
    """Everything on_step hears, in order."""
    news = []
    ask_supervisor(question, app=app, on_step=lambda desk, state: news.append((desk, state)))
    return news


def test_the_watcher_hears_every_desk_start_and_finish():
    sql, docs, _ = fake_desks()
    app = build_supervisor_graph(route=fake_router(decision("sql", sql_question=Q)), sql=sql, docs=docs)
    assert news_from(app) == [("supervisor", "working"), ("supervisor", "done"), ("sql_desk", "working"), ("sql_desk", "done"),
                              ("combine", "working"), ("combine", "done")]


def test_the_watcher_hears_both_desks_start_before_one_finishes():
    sql, docs, _ = fake_desks()
    app = build_supervisor_graph(route=fake_router(decision("both", sql_question=Q, docs_question=Q)), sql=sql, docs=docs,
                                 combine_slips=partial(combine, ask=fake_join))
    heard = news_from(app)[2:6]
    assert sorted(heard[:2]) == [("docs_desk", "working"), ("sql_desk", "working")]
    assert sorted(heard[2:]) == [("docs_desk", "done"), ("sql_desk", "done")]


def test_the_watcher_hears_that_an_action_waits_for_a_person():
    app = build_supervisor_graph(route=fake_router(decision("action")), propose=lambda question: proposal(question, "ready_for_approval", "Block card 7."))
    assert news_from(app)[-2:] == [("approval", "working"), ("approval", "waiting")]
