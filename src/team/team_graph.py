"""The team on a fixed route: the SQL worker's desk, then the docs worker's desk, each adding its reply slip.

    START -> sql_desk -> docs_desk -> END

No supervisor yet: every question visits BOTH desks, even when one of them cannot help.
That waste is the reason for B3, where a supervisor (an AI manager) chooses the desks.

Run it:  python -m src.team.team_graph "How many loans does the bank have?"   (about 3 Groq calls)
"""

import operator
import sys
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from src.team.docs_worker import docs_worker
from src.team.reply import Reply, reply_to_text
from src.team.sql_worker import sql_worker


class TeamCase(TypedDict):
    question: str
    replies: Annotated[list[Reply], operator.add]  # each desk ADDS its slip; no desk overwrites another desk's slip


def build_team_graph(sql=sql_worker, docs=docs_worker):
    """Wire the two workers in as desks. `sql` and `docs` can be swapped for fakes in tests."""

    def sql_desk(state: TeamCase) -> dict:
        return {"replies": [sql(state["question"])]}

    def docs_desk(state: TeamCase) -> dict:
        return {"replies": [docs(state["question"])]}

    graph = StateGraph(TeamCase)
    graph.add_node("sql_desk", sql_desk)
    graph.add_node("docs_desk", docs_desk)
    graph.add_edge(START, "sql_desk")
    graph.add_edge("sql_desk", "docs_desk")
    graph.add_edge("docs_desk", END)
    return graph.compile()


def ask_team(question, app=None) -> list[Reply]:
    """Send one question along the fixed route and return every reply slip, in desk order."""
    if app is None:
        app = build_team_graph()
    return app.invoke({"question": question, "replies": []})["replies"]


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans does the bank have?"
    for slip in ask_team(question):
        print(reply_to_text(slip))
        print()