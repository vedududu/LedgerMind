"""Tests for the API. FastAPI's own TestClient calls it without starting a server; the desks are fakes."""

import pytest
from fastapi.testclient import TestClient

from src.product import api
from src.team.reply import make_reply
from src.team.router import decision
from src.team.supervisor import build_supervisor_graph


@pytest.fixture
def client(monkeypatch):
    """client.team(route, ...) chooses which fake team answers. The actions desk is always the API's own."""
    def team(route="sql", status="answered", answer="The answer is 88."):
        def build(**desks):
            slip = make_reply("sql", "q", status, answer, *(("high", ["SQL: SELECT 88"]) if status == "answered" else ()))
            return build_supervisor_graph(route=lambda question: decision(route, sql_question=question), sql=lambda question: slip, **desks)
        monkeypatch.setattr(api, "build_supervisor_graph", build)
        api.office.cache_clear()

    test_client = TestClient(api.app)
    test_client.team = team
    team()
    yield test_client
    api.office.cache_clear()


def ask(client, question="How many gold cards are there?"):
    return client.post("/ask", json={"question": question})


def test_the_api_is_awake(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_a_question_gets_its_answer_as_json(client):
    reply = ask(client)
    assert reply.status_code == 200
    assert reply.json() == {"status": "answered", "answer": "The answer is 88.", "confidence": "high",
                            "desks": ["sql"], "sources": ["SQL: SELECT 88"]}


def test_an_action_is_turned_away(client):
    client.team(route="action")
    reply = ask(client, "Block card 100, it was stolen.").json()
    assert (reply["status"], reply["answer"]) == ("no_action", api.NO_ACTIONS)


def test_our_raw_errors_stay_private(client):
    client.team(status="error", answer="The SQL agent failed: secret path C:/bank")
    reply = ask(client)
    assert (reply.status_code, reply.json()) == (503, {"detail": api.SORRY})


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "x" * 501}, {"question": 5}, {"words": "hello"}])
def test_a_bad_question_is_refused_before_the_office_sees_it(client, body):
    client.team(status="error", answer="nobody may ask me")
    assert client.post("/ask", json=body).status_code == 422  # FastAPI's number for "I cannot read this form"


def test_the_help_page_lists_the_ask_desk(client):
    assert client.get("/docs").status_code == 200
    assert "/ask" in client.get("/openapi.json").json()["paths"]


def test_the_team_is_built_only_once(client):
    assert api.office() is api.office()
