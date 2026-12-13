"""The supervisor: the whole team in one LangGraph graph.

    START -> supervisor (the router: 1 small AI call)
          -> a QUESTION: sql_desk, docs_desk, both AT THE SAME TIME, or straight to the answer
             (clarify, out_of_scope)
             -> docs first: when the records part needs a rule's value, the docs desk goes first and the
                SQL desk gets the rule it found
             -> second opinion: if the only desk asked says "cannot answer", the OTHER desk is asked, once
             -> combine (one final answer) -> END
          -> an ACTION: actions_desk (the AI proposes, the rules check)
             -> approval: PAUSE until a person answers -> carry_out (do it or not, and log it) -> END

A paused case is kept under its case id. ask_supervisor() starts a case, answer_case() answers a paused one.
Emergency brake: a run may take at most MAX_STEPS steps (LangGraph's own default is 10,007).

Run it:  python -m src.team.supervisor "How many loans are running in debt?"
"""

import operator
import sqlite3
import sys
import uuid
from functools import lru_cache
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.actions.actions_desk import proposal as make_proposal
from src.actions.actions_desk import propose_action
from src.actions.approval import carry_out, read_decision
from src.llm import AIBusy
from src.sql_agent.schema_reader import PROJECT_ROOT
from src.team.combiner import combine, final_answer
from src.team.docs_worker import docs_worker
from src.team.reply import Reply
from src.team.router import route_question
from src.team.sql_worker import sql_worker
from src.team.trace import TRACE_DB, watched

MAX_STEPS = 6  # the longest real run visits 4 nodes (supervisor, sql_desk, docs_desk, combine) and needs a limit of 5
TOO_MANY_STEPS = "The team took too many steps on this question and was stopped. Please ask a person."
OTHER_DESK = {"sql": "docs_desk", "docs": "sql_desk"}
WAITING = "waiting_for_approval"
CASES_DB = PROJECT_ROOT / "data" / "cases.db"  # the filing cabinet: only cases that wait for a person


class SupervisorCase(TypedDict):
    case_id: str
    question: str
    decision: dict                               # the router's choice: route, the part for each desk, reason
    slips: Annotated[list[Reply], operator.add]  # every desk ADDS its slip
    visited: Annotated[list[str], operator.add]  # the desks asked so far, in order
    proposal: dict                               # actions only: the checked form from the actions desk
    approval: dict | None                        # actions only: the person's decision (None = not clear yet)
    approval_problem: str                        # actions only: why the person must answer again
    final: dict                                  # the one answer the person sees


def work_together(decision) -> bool:
    """Do both desks work at the same time? Not when one of them needs the other's answer first."""
    return decision["route"] == "both" and not decision.get("docs_first")


def first_desk(state: SupervisorCase) -> str | list[str]:
    """After the router: which desk goes first (or both at once), or straight to the final answer."""
    if work_together(state["decision"]):
        return ["sql_desk", "docs_desk"]  # a list: LangGraph starts both at the same time and waits for both
    desks = {"sql": "sql_desk", "both": "docs_desk", "docs": "docs_desk", "action": "actions_desk"}
    return desks.get(state["decision"]["route"], "combine")


def next_desk(state: SupervisorCase) -> str:
    """After a desk: the count that needed a rule first, a second opinion (once), or the final answer."""
    route, visited = state["decision"]["route"], state["visited"]
    if route == "both" and state["decision"].get("docs_first"):  # no rule found -> the count cannot be made
        found_rule = state["slips"][-1]["status"] == "answered"
        return "sql_desk" if "sql" not in visited and found_rule else "combine"
    if route in OTHER_DESK and len(visited) == 1 and state["slips"][-1]["status"] == "cannot_answer":
        return OTHER_DESK[route]
    return "combine"


def after_proposal(state: SupervisorCase) -> str:
    """Only a proposal that passed every policy rule is shown to a person."""
    return "approval" if state["proposal"]["status"] == "ready_for_approval" else END


def after_approval(state: SupervisorCase) -> str:
    """A clear answer is carried out (or logged as rejected). An unclear one is asked again."""
    return "carry_out" if state["approval"] else "approval"


def sql_question_for(state: SupervisorCase) -> str:
    """The SQL desk's question. In a docs-first case it also gets the rule that the docs desk found."""
    question = state["decision"]["sql_question"] or state["question"]  # a second opinion has no sql part
    if state["decision"].get("docs_first"):  # the SQL desk is only asked once the docs desk found the rule
        question += f" Use this rule from the bank's policies: {state['slips'][-1]['answer']}"
    return question


def build_supervisor_graph(route=route_question, sql=sql_worker, docs=docs_worker, combine_slips=combine,
                           propose=propose_action, act=carry_out, checkpointer=None, trace_db=None):
    """Wire the whole team. Every part can be swapped for a fake in tests. With a trace_db, a guard notes what each desk did."""

    def supervisor(state: SupervisorCase) -> dict:
        return {"decision": route(state["question"])}

    def sql_desk(state: SupervisorCase) -> dict:
        return {"slips": [sql(sql_question_for(state))], "visited": ["sql"]}

    def docs_desk(state: SupervisorCase) -> dict:
        return {"slips": [docs(state["decision"]["docs_question"] or state["question"])], "visited": ["docs"]}

    def combine_desk(state: SupervisorCase) -> dict:
        slips = state["slips"]
        if work_together(state["decision"]):  # two desks at once: always the records first, then the rules
            slips = sorted(slips, key=lambda slip: slip["agent"] == "docs")
        return {"final": combine_slips(state["question"], state["decision"], slips)}

    def actions_desk(state: SupervisorCase) -> dict:
        """The AI fills in a form and the rules check it. If it is not ready, its message is the final answer."""
        try:
            found = propose(state["question"])
        except Exception as error:  # for example data/actions.db was never built
            found = make_proposal(state["question"], "error", f"The actions desk failed: {error}")
        return {"proposal": found, "visited": ["actions"],
                "final": final_answer(state["question"], "action", found["status"], found["message"], problems=found["problems"])}

    def approval(state: SupervisorCase) -> dict:
        """PAUSE here. Nothing above this line may change anything: LangGraph runs this desk again after the pause."""
        answer = interrupt({"case_id": state["case_id"], "message": state["proposal"]["message"],
                            "problems": state["proposal"]["problems"] + [p for p in [state.get("approval_problem")] if p]})
        decision, problem = read_decision(answer)
        return {"approval": decision, "approval_problem": problem}

    def carry_out_desk(state: SupervisorCase) -> dict:
        try:
            result = act(state["case_id"], state["proposal"], state["approval"])
        except Exception as error:  # the database failed: the block/refund and its log line are undone together
            result = {"status": "error", "message": f"Nothing was changed: the action failed ({error})."}
        return {"final": final_answer(state["question"], "action", result["status"], result["message"],
                                      problems=state["proposal"]["problems"])}

    graph = StateGraph(SupervisorCase)
    desks = {"supervisor": supervisor, "sql_desk": sql_desk, "docs_desk": docs_desk, "combine": combine_desk,
             "actions_desk": actions_desk, "approval": approval, "carry_out": carry_out_desk}
    for name, work in desks.items():
        graph.add_node(name, watched(name, work, trace_db) if trace_db else work)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", first_desk, ["sql_desk", "docs_desk", "actions_desk", "combine"])
    graph.add_conditional_edges("sql_desk", next_desk, ["docs_desk", "combine"])
    graph.add_conditional_edges("docs_desk", next_desk, ["sql_desk", "combine"])
    graph.add_edge("combine", END)
    graph.add_conditional_edges("actions_desk", after_proposal, ["approval", END])
    graph.add_conditional_edges("approval", after_approval, ["carry_out", "approval"])
    graph.add_edge("carry_out", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver())  # the filing cabinet for paused cases


def open_cabinet(path=CASES_DB):
    """The filing cabinet as a file, so a paused case is still there after the program is closed."""
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


@lru_cache
def the_team():
    """The real team, built once, with the cabinet in data/cases.db and the trace in data/trace.db."""
    return build_supervisor_graph(checkpointer=open_cabinet(), trace_db=TRACE_DB)

def settings(case_id, max_steps=MAX_STEPS):
    """LangGraph's run settings: which case this is, and the emergency brake."""
    return {"configurable": {"thread_id": case_id}, "recursion_limit": max_steps}


def put_away(app, case):
    """A paused case gets a question for the person, and stays in the cabinet. A finished case leaves the cabinet."""
    if "__interrupt__" in case:
        waiting = case["__interrupt__"][0].value
        case["final"] = final_answer(case["question"], "action", WAITING, waiting["message"], problems=waiting["problems"])
    else:
        app.checkpointer.delete_thread(case["case_id"])
    return case


def run_and_tell(app, start, run_settings, on_step):
    """Run the graph. on_step(desk, state) hears at once when a desk starts ("working"), finishes ("done") or pauses ("waiting")."""
    for kind, news in app.stream(start, run_settings, stream_mode=["values", "tasks"]):
        if kind == "values":
            case = news  # the whole case so far; the last one is the finished case
        elif "input" in news:
            on_step(news["name"], "working")
        else:
            on_step(news["name"], "waiting" if news["interrupts"] else "done")
    return case


def ask_supervisor(question, app=None, max_steps=MAX_STEPS, on_step=None):
    """Run one question through the team. Returns the whole case: case id, decision, slips, desks asked, final answer."""
    app, case_id = app or the_team(), f"case-{uuid.uuid4().hex[:8]}"
    start = {"case_id": case_id, "question": question, "slips": [], "visited": []}
    try:
        case = run_and_tell(app, start, settings(case_id, max_steps), on_step or (lambda desk, state: None))
    except GraphRecursionError:  # the emergency brake: stop, and say so honestly
        case = start | {"decision": {}, "final": final_answer(question, "", "error", TOO_MANY_STEPS)}
    except AIBusy as busy:  # nobody could even choose a desk
        case = start | {"decision": {}, "final": final_answer(question, "", "error", str(busy))}
    return put_away(app, case)


def is_waiting(app, case_id):
    """Is this case in the cabinet, paused at the approval desk?"""
    return app.get_state(settings(case_id)).next == ("approval",)


def waiting_cases(app=None):
    """Every case that waits for a person, in the order they were asked: its case id, the question and the proposal."""
    app, asked_at = app or the_team(), {}
    for saved in app.checkpointer.list(None):  # a case has several saved copies: its oldest one tells when it was asked
        case_id, time = saved.config["configurable"]["thread_id"], saved.checkpoint["ts"]
        asked_at[case_id] = min(time, asked_at.get(case_id, time))
    files = [app.get_state(settings(case_id)).values for case_id in sorted(asked_at, key=asked_at.get) if is_waiting(app, case_id)]
    return [{"case_id": file["case_id"], "question": file["question"], "message": file["proposal"]["message"],
             "problems": file["proposal"]["problems"]} for file in files]

def answer_case(case_id, answer, app=None):
    """Give a person's answer to a paused case: {"decision": "approve" or "reject", "staff_name": ..., "reason": ...}."""
    app = app or the_team()
    if not is_waiting(app, case_id):  # unknown, or already answered
        return {"case_id": case_id, "final": final_answer("", "action", "not_waiting", f"{case_id} is not waiting for an answer.")}
    return put_away(app, app.invoke(Command(resume=answer), settings(case_id)))


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans are running in debt?"
    case = ask_supervisor(question)
    final = case["final"]
    print("Question:  ", question)
    print("Route:     ", final["route"], "· desks asked:", " -> ".join(case["visited"]) or "none")
    print("Status:    ", final["status"])
    print("Answer:    ", final["answer"])
    print("Confidence:", final["confidence"] or "-")
    for source in final["sources"]:
        print("Source:    ", source)
    for problem in case["decision"].get("problems", []) + final["problems"]:
        print("Problem:   ", problem)
    if final["status"] == WAITING:
        print(f"PAUSED:     {case['case_id']} waits for a person. Nothing has been changed.")