"""The supervisor: the whole team in one LangGraph graph.

    START -> supervisor (the router: 1 small AI call)
          -> sql_desk, docs_desk, both desks one after the other, or straight to the answer (clarify, out_of_scope)
          -> docs first: when the records part needs a rule's value, the docs desk goes first and the SQL desk
             gets the rule it found
          -> second opinion: if the only desk asked says "cannot answer", the OTHER desk is asked, once
          -> combine (one final answer) -> END

Emergency brake: a run may take at most MAX_STEPS steps (LangGraph's own default is 10,007).

Run it:  python -m src.team.supervisor "How many loans are running in debt?"
"""

import operator
import sys
from typing import Annotated, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from src.team.combiner import combine, final_answer
from src.team.docs_worker import docs_worker
from src.team.reply import Reply
from src.team.router import route_question
from src.team.sql_worker import sql_worker

MAX_STEPS = 6  # the longest real run visits 4 nodes (supervisor, sql_desk, docs_desk, combine) and needs a limit of 5
TOO_MANY_STEPS = "The team took too many steps on this question and was stopped. Please ask a person."
OTHER_DESK = {"sql": "docs_desk", "docs": "sql_desk"}


class SupervisorCase(TypedDict):
    question: str
    decision: dict                               # the router's choice: route, the part for each desk, reason
    slips: Annotated[list[Reply], operator.add]  # every desk ADDS its slip
    visited: Annotated[list[str], operator.add]  # the desks asked so far, in order
    final: dict                                  # the one answer the person sees


def first_desk(state: SupervisorCase) -> str:
    """After the router: which desk goes first, or straight to the final answer."""
    if state["decision"]["route"] == "both" and state["decision"].get("docs_first"):
        return "docs_desk"
    return {"sql": "sql_desk", "both": "sql_desk", "docs": "docs_desk"}.get(state["decision"]["route"], "combine")


def next_desk(state: SupervisorCase) -> str:
    """After a desk: the second half of a 'both' question, a second opinion (once), or the final answer."""
    route, visited = state["decision"]["route"], state["visited"]
    if route == "both" and state["decision"].get("docs_first"):  # no rule found -> the count cannot be made
        found_rule = state["slips"][-1]["status"] == "answered"
        return "sql_desk" if "sql" not in visited and found_rule else "combine"
    if route == "both" and "docs" not in visited:
        return "docs_desk"
    if route in OTHER_DESK and len(visited) == 1 and state["slips"][-1]["status"] == "cannot_answer":
        return OTHER_DESK[route]
    return "combine"


def sql_question_for(state: SupervisorCase) -> str:
    """The SQL desk's question. In a docs-first case it also gets the rule that the docs desk found."""
    question = state["decision"]["sql_question"] or state["question"]  # a second opinion has no sql part
    if state["decision"].get("docs_first"):  # the SQL desk is only asked once the docs desk found the rule
        question += f" Use this rule from the bank's policies: {state['slips'][-1]['answer']}"
    return question


def build_supervisor_graph(route=route_question, sql=sql_worker, docs=docs_worker, combine_slips=combine):
    """Wire the router, the two desks and the combiner. Every part can be swapped for a fake in tests."""

    def supervisor(state: SupervisorCase) -> dict:
        return {"decision": route(state["question"])}

    def sql_desk(state: SupervisorCase) -> dict:
        return {"slips": [sql(sql_question_for(state))], "visited": ["sql"]}

    def docs_desk(state: SupervisorCase) -> dict:
        return {"slips": [docs(state["decision"]["docs_question"] or state["question"])], "visited": ["docs"]}

    def combine_desk(state: SupervisorCase) -> dict:
        return {"final": combine_slips(state["question"], state["decision"], state["slips"])}

    graph = StateGraph(SupervisorCase)
    graph.add_node("supervisor", supervisor)
    graph.add_node("sql_desk", sql_desk)
    graph.add_node("docs_desk", docs_desk)
    graph.add_node("combine", combine_desk)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", first_desk, ["sql_desk", "docs_desk", "combine"])
    graph.add_conditional_edges("sql_desk", next_desk, ["docs_desk", "combine"])
    graph.add_conditional_edges("docs_desk", next_desk, ["sql_desk", "combine"])
    graph.add_edge("combine", END)
    return graph.compile()


def ask_supervisor(question, app=None, max_steps=MAX_STEPS):
    """Run one question through the team. Returns the whole case: decision, slips, desks asked, final answer."""
    if app is None:
        app = build_supervisor_graph()
    try:
        return app.invoke({"question": question, "slips": [], "visited": []}, {"recursion_limit": max_steps})
    except GraphRecursionError:  # the emergency brake: stop, and say so honestly
        return {"question": question, "decision": {}, "slips": [], "visited": [],
                "final": final_answer(question, "", "error", TOO_MANY_STEPS)}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans are running in debt?"
    case = ask_supervisor(question)
    final = case["final"]
    print("Question:  ", question)
    print("Route:     ", final["route"], "· desks asked:", " -> ".join(case["visited"]) or "none")
    print("Answer:    ", final["answer"])
    print("Confidence:", final["confidence"] or "-")
    for source in final["sources"]:
        print("Source:    ", source)
    for problem in case["decision"].get("problems", []) + final["problems"]:
        print("Problem:   ", problem)