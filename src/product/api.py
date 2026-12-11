"""The API: other programs send a question and get the answer back as JSON.

It only answers QUESTIONS. A request to block a card or refund a payment is turned away:
that needs a person's yes, and only the website has an Approve button.

Run it:  python -m uvicorn src.product.api:app     then open  http://localhost:8000/docs
"""

from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.actions.actions_desk import proposal
from src.team.supervisor import ask_supervisor, build_supervisor_graph

NO_ACTIONS = "The API only answers questions. To block a card or refund a payment, use the website: a person must approve it there."
SORRY = "The office could not answer right now. Please try again in a few minutes."

app = FastAPI(title="LedgerMind", description="Ask the AI office of a pretend bank about its records and its rules.")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500, examples=["How many gold cards are there?"])


class Answer(BaseModel):
    status: str                # answered, cannot_answer, needs_clarification or no_action
    answer: str
    confidence: str | None     # high, medium or low
    desks: list[str]           # who worked on it: "sql", "docs" or "actions"
    sources: list[str]         # the SQL that ran, or the policy sections


@lru_cache
def office():
    """The real team, but its actions desk turns everybody away."""
    return build_supervisor_graph(propose=lambda request: proposal(request, "no_action", NO_ACTIONS))


@app.get("/health")
def health():
    """Is the API awake?"""
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Question, team=Depends(office)) -> Answer:
    """Ask one question."""
    case = ask_supervisor(body.question, app=team)
    final = case["final"]
    if final["status"] == "error":  # 503 = "not available right now". Our raw error messages stay private.
        raise HTTPException(status_code=503, detail=SORRY)
    return Answer(status=final["status"], answer=final["answer"], confidence=final["confidence"],
                  desks=case["visited"], sources=final["sources"])