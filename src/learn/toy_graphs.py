"""Learning LangGraph on toys (no AI, no database): a bank "case file" passed from desk to desk.

Run it:  python -m src.learn.toy_graphs
"""

import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

# ---------------------------------------------------------------------------
# Step 1.2: the first graph. A state, two nodes, and the edges between them.
# ---------------------------------------------------------------------------
class CaseFile(TypedDict):
    question: str
    cleaned: str
    answer: str

def clean_question(state: CaseFile) -> dict:
    """Desk 1: tidy the question (extra spaces, capital letters)."""
    cleaned = " ".join(state["question"].split()).lower()
    return {"cleaned": cleaned}

def write_answer(state: CaseFile) -> dict:
    """Desk 2: a pretend answer, so we can see the file arrive."""
    return {"answer": f"Desk 2 received: '{state['cleaned']}'"}

def build_first_graph():
    """START -> clean_question -> write_answer -> END"""
    graph = StateGraph(CaseFile)
    graph.add_node("clean_question", clean_question)
    graph.add_node("write_answer", write_answer)
    graph.add_edge(START, "clean_question")
    graph.add_edge("clean_question", "write_answer")
    graph.add_edge("write_answer", END)
    return graph.compile()

# ---------------------------------------------------------------------------
# Step 1.3: branching. A desk decides where the file goes next.
# ---------------------------------------------------------------------------
class RoutedCase(TypedDict):
    question: str
    route: str
    answer: str

RULE_WORDS = ("policy", "rule", "allowed", "can i", "dispute", "fee")
RECORD_WORDS = ("how many", "how much", "total", "list", "which")

def route_question(state: RoutedCase) -> dict:
    """The toy manager: look for clue words and write the chosen route into the file."""
    question = state["question"].lower()
    if any(word in question for word in RULE_WORDS):
        route = "rules"
    elif any(word in question for word in RECORD_WORDS):
        route = "records"
    else:
        route = "unsure"
    return {"route": route}

def records_clerk(state: RoutedCase) -> dict:
    return {"answer": "Records clerk: I would look this up in the database."}

def rules_clerk(state: RoutedCase) -> dict:
    return {"answer": "Rule-book clerk: I would look this up in the policies."}

def ask_back(state: RoutedCase) -> dict:
    return {"answer": "Manager: I am not sure who should handle this. Can you tell me more?"}

def pick_next_desk(state: RoutedCase) -> str:
    """Read the route the manager wrote; LangGraph uses it to choose the next desk."""
    return state["route"]

def build_branching_graph():
    """START -> route_question -> (records_clerk | rules_clerk | ask_back) -> END"""
    graph = StateGraph(RoutedCase)
    graph.add_node("route_question", route_question)
    graph.add_node("records_clerk", records_clerk)
    graph.add_node("rules_clerk", rules_clerk)
    graph.add_node("ask_back", ask_back)
    graph.add_edge(START, "route_question")
    graph.add_conditional_edges(
        "route_question",
        pick_next_desk,
        {"records": "records_clerk", "rules": "rules_clerk", "unsure": "ask_back"},
    )
    for desk in ("records_clerk", "rules_clerk", "ask_back"):
        graph.add_edge(desk, END)
    return graph.compile()

# ---------------------------------------------------------------------------
# Step 1.4: a loop with a safety limit. Write, check, and try again (at most 3 times).
# ---------------------------------------------------------------------------
MAX_TRIES = 3

class DraftCase(TypedDict):
    question: str
    good_on_try: int  # toy only: which try gives a good draft (0 = never), to imitate an AI that sometimes needs retries
    draft: str
    tries: int
    approved: bool
    history: Annotated[list[str], operator.add]  # every desk ADDS lines here instead of replacing them

def write_draft(state: DraftCase) -> dict:
    """The writer: produce a draft. In the toy, only the 'good' try includes a source."""
    tries = state.get("tries", 0) + 1
    if tries == state["good_on_try"]:
        draft = f"Answer v{tries} (source: Cards Policy > Payment limits)"
    else:
        draft = f"Answer v{tries} (no source)"
    return {"tries": tries, "draft": draft, "history": [f"try {tries}: wrote '{draft}'"]}

def check_draft(state: DraftCase) -> dict:
    """The checker: a draft is only good if it names its source."""
    approved = "source:" in state["draft"]
    verdict = "passed" if approved else "failed (no source)"
    return {"approved": approved, "history": [f"try {state['tries']}: check {verdict}"]}

def after_check(state: DraftCase) -> str:
    """Decide what happens after the check: finish, try again, or give up."""
    if state["approved"]:
        return "done"
    if state["tries"] >= MAX_TRIES:
        return "give_up"
    return "try_again"

def give_up(state: DraftCase) -> dict:
    """Stop politely instead of looping forever."""
    return {"draft": "Sorry, I could not write an answer with a source. A person should look at this.",
            "history": [f"gave up after {state['tries']} tries"]}

def build_loop_graph():
    """START -> write_draft -> check_draft -> (back to write_draft | END | give_up -> END)"""
    graph = StateGraph(DraftCase)
    graph.add_node("write_draft", write_draft)
    graph.add_node("check_draft", check_draft)
    graph.add_node("give_up", give_up)
    graph.add_edge(START, "write_draft")
    graph.add_edge("write_draft", "check_draft")
    graph.add_conditional_edges(
        "check_draft",
        after_check,
        {"done": END, "try_again": "write_draft", "give_up": "give_up"},
    )
    graph.add_edge("give_up", END)
    return graph.compile()

# ---------------------------------------------------------------------------
# Step 1.5: pause and resume. A risky action waits for a person to approve it.
# ---------------------------------------------------------------------------
class ActionCase(TypedDict):
    request: str
    action: str
    decision: str
    result: str

def prepare_action(state: ActionCase) -> dict:
    """The clerk: turn the request into one exact action (the toy always blocks card 1234)."""
    return {"action": f"block card 1234 (reason: {state['request']})"}

def ask_human(state: ActionCase) -> dict:
    """Pause here. LangGraph saves the case file and waits until a person answers."""
    decision = interrupt({"question": "Approve this action?", "action": state["action"]})
    return {"decision": decision}

def after_decision(state: ActionCase) -> str:
    """Only the exact word 'approve' lets the action happen. Anything else means no."""
    return "approved" if state["decision"] == "approve" else "rejected"

def do_action(state: ActionCase) -> dict:
    return {"result": f"DONE: {state['action']}"}

def cancel_action(state: ActionCase) -> dict:
    return {"result": "CANCELLED: the action was not approved, nothing was changed."}

def build_approval_graph():
    """START -> prepare_action -> ask_human (PAUSE) -> (do_action | cancel_action) -> END"""
    graph = StateGraph(ActionCase)
    graph.add_node("prepare_action", prepare_action)
    graph.add_node("ask_human", ask_human)
    graph.add_node("do_action", do_action)
    graph.add_node("cancel_action", cancel_action)
    graph.add_edge(START, "prepare_action")
    graph.add_edge("prepare_action", "ask_human")
    graph.add_conditional_edges(
        "ask_human",
        after_decision,
        {"approved": "do_action", "rejected": "cancel_action"},
    )
    graph.add_edge("do_action", END)
    graph.add_edge("cancel_action", END)
    return graph.compile(checkpointer=InMemorySaver())  # the checkpointer is the filing cabinet for paused files

def desks_visited(app, start):
    """Run a graph with stream() and list the desks the file passed through, in order."""
    return [desk for update in app.stream(start) for desk in update]

if __name__ == "__main__":
    print("=== Step 1.2: the first graph ===")
    first = build_first_graph()
    question = "  How many LOANS   does the bank have? "
    print("1) invoke(): run the whole graph, get the final case file")
    print("  ", first.invoke({"question": question}))
    print("2) stream(): watch the file move, one desk at a time")
    for update in first.stream({"question": question}):
        print("  ", update)

    print("\n=== Step 1.3: branching ===")
    branching = build_branching_graph()
    for question in [
        "How many loans does the bank have?",
        "Is a gold card allowed for a 15-year-old?",
        "Good morning!",
        "How many clients paid a fee last month?",
    ]:
        final = branching.invoke({"question": question})
        path = " -> ".join(desks_visited(branching, {"question": question}))
        print(f"\nQ: {question}")
        print(f"   route: {final['route']}   desks: {path}")
        print(f"   {final['answer']}")

    print("\n=== Step 1.4: a loop with a safety limit ===")
    loop = build_loop_graph()
    for good_on_try, label in [(1, "good first time"), (2, "good on the 2nd try"), (0, "never good")]:
        final = loop.invoke({"question": "What is the gold card limit?", "good_on_try": good_on_try})
        print(f"\nCase: {label}")
        for line in final["history"]:
            print("   ", line)
        print(f"   FINAL: {final['draft']}")

    print("\nLangGraph's own emergency brake (recursion_limit = 4 steps):")
    try:
        loop.invoke({"question": "What is the gold card limit?", "good_on_try": 0}, {"recursion_limit": 4})
    except GraphRecursionError:
        print("    GraphRecursionError: the graph took more than 4 steps, so LangGraph stopped it.")

    print("\n=== Step 1.5: pause and resume (human approval) ===")
    approval = build_approval_graph()
    cases = {"case-A": "customer says the card was stolen", "case-B": "customer lost the card at a mall"}
    for case_id, request in cases.items():
        config = {"configurable": {"thread_id": case_id}}
        paused = approval.invoke({"request": request}, config)
        waiting = paused["__interrupt__"][0].value
        print(f"\n{case_id} PAUSED. Question for the manager: {waiting['question']}")
        print(f"   action: {waiting['action']}")
        print(f"   next desk waiting: {approval.get_state(config).next}")

    print("\nLater, the manager answers each case by its thread_id:")
    for case_id, answer in [("case-B", "reject"), ("case-A", "approve")]:
        config = {"configurable": {"thread_id": case_id}}
        final = approval.invoke(Command(resume=answer), config)
        print(f"   {case_id}: manager said '{answer}' -> {final['result']}")