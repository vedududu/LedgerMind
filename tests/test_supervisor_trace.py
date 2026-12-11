"""Tests for the trace of the whole team: every desk that works leaves one row, and the answers stay the same."""

import json
import threading
from functools import partial

from src import llm
from src.actions.actions_desk import proposal
from src.team import supervisor
from src.team.combiner import combine
from src.team.reply import make_reply
from src.team.router import decision
from src.team.supervisor import answer_case, ask_supervisor, build_supervisor_graph
from src.team.trace import TRACE_DB, steps_of

YES = {"decision": "approve", "staff_name": "Priya", "reason": "client phoned"}


def team(route, trace_db):
    """The real graph with fake desks."""
    return build_supervisor_graph(
        route=lambda question: decision(route, sql_question=question),
        sql=lambda question: make_reply("sql", question, "answered", "There are 682 loans.", "high", ["SQL: ..."]),
        propose=lambda question: proposal(question, "ready_for_approval", "Block card 7.", "block_card", {"card_id": 7}),
        act=lambda case_id, form, answer: {"status": "done", "message": "Card 7 is now blocked."},
        trace_db=trace_db)


def rows(case, trace_db):
    return [(step["desk"], step["what_happened"]) for step in steps_of(case["case_id"], trace_db)]


def test_a_question_leaves_one_row_for_each_desk(tmp_path):
    case = ask_supervisor("How many loans?", app=team("sql", tmp_path / "trace.db"))
    assert case["final"]["answer"] == "There are 682 loans."
    assert rows(case, tmp_path / "trace.db") == [
        ("supervisor", "route: sql"), ("sql_desk", "answered (high): There are 682 loans."), ("combine", "answered: There are 682 loans.")]


def test_an_action_is_one_story_from_the_question_to_the_deed(tmp_path):
    app = team("action", tmp_path / "trace.db")
    case = ask_supervisor("Block card 7", app=app)
    other = ask_supervisor("Block card 7 again", app=app)  # another case in between must not mix in
    answer_case(case["case_id"], {**YES, "decision": "ok"}, app=app)
    assert answer_case(case["case_id"], YES, app=app)["final"]["status"] == "done"
    paused = ("approval", "paused: waiting for a person")
    assert rows(case, tmp_path / "trace.db") == [
        ("supervisor", "route: action"), ("actions_desk", "ready_for_approval: Block card 7."), paused,
        ("approval", "unclear: Type exactly 'approve' or 'reject', not 'ok'."), paused,
        ("approval", "approved by Priya"), ("carry_out", "done: Card 7 is now blocked.")]
    assert len(rows(other, tmp_path / "trace.db")) == 3


def test_a_broken_trace_changes_nothing_for_the_person(tmp_path):
    app = team("action", tmp_path / "missing folder" / "trace.db")
    case = ask_supervisor("Block card 7", app=app)
    assert case["final"]["status"] == "waiting_for_approval"
    assert answer_case(case["case_id"], YES, app=app)["final"]["status"] == "done"


def test_without_a_trace_file_nothing_is_noted(tmp_path, capsys):
    ask_supervisor("How many loans?", app=team("sql", None))
    assert list(tmp_path.iterdir()) == [] and capsys.readouterr().err == ""


def test_the_real_team_has_a_guard(monkeypatch):
    built = {}
    monkeypatch.setattr(supervisor, "build_supervisor_graph", lambda **parts: built.update(parts))
    monkeypatch.setattr(supervisor, "open_cabinet", lambda: "the cabinet")
    supervisor.the_team.__wrapped__()  # build it without keeping it
    assert built == {"checkpointer": "the cabinet", "trace_db": TRACE_DB}


def test_two_desks_at_once_each_count_their_own_tokens(tmp_path):
    handshake = threading.Barrier(2, timeout=5)  # both desks must be at work at this moment

    def desk(agent, tokens, question):
        handshake.wait()
        llm._meter.get()["in"] += tokens  # what llm.send() does after every AI call
        handshake.wait()
        return make_reply(agent, question, "answered", f"{agent} answer", "high", [f"{agent} source"])

    app = build_supervisor_graph(route=lambda question: decision("both", "part 1", "part 2"), sql=partial(desk, "sql", 700),
                                 docs=partial(desk, "docs", 50), trace_db=tmp_path / "trace.db",
                                 combine_slips=partial(combine, ask=lambda *args, **kwargs: json.dumps({"answer": "Both."})))
    case = ask_supervisor("Two things?", app=app)
    tokens = {step["desk"]: step["tokens_in"] for step in steps_of(case["case_id"], tmp_path / "trace.db")}
    assert tokens == {"supervisor": 0, "sql_desk": 700, "docs_desk": 50, "combine": 0}
