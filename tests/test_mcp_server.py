"""Tests for the MCP server. The SDK's own Client talks to it inside Python; the desks are fakes."""

import asyncio

import pytest
from mcp import Client

from src.product import mcp_server
from src.team.reply import make_reply


def talk(work):
    """Connect a pretend assistant to the server, let it do one thing, and return what it got."""
    async def connect():
        async with Client(mcp_server.mcp) as assistant:
            return await work(assistant)
    return asyncio.run(connect())


def use(tool, question):
    result = talk(lambda assistant: assistant.call_tool(tool, {"question": question}))
    return result.content[0].text


@pytest.fixture
def desks(monkeypatch):
    """Two fake desks that remember what they were asked."""
    asked = []

    def sql(question):
        asked.append(("sql", question))
        return make_reply("sql", question, "answered", "The answer is 88.", "high", ["SQL: SELECT 88"])

    def docs(question):
        asked.append(("docs", question))
        return make_reply("docs", question, "cannot_answer", "The bank's policies do not cover this question.")

    monkeypatch.setattr(mcp_server, "sql_worker", sql)
    monkeypatch.setattr(mcp_server, "docs_worker", docs)
    return asked


def test_the_only_tools_are_the_two_look_up_desks():
    tools = talk(lambda assistant: assistant.list_tools()).tools
    assert [tool.name for tool in tools] == ["ask_database", "ask_policies"]  # NEVER a tool that blocks or refunds


def test_every_tool_explains_itself_to_the_assistant():
    database, policies = talk(lambda assistant: assistant.list_tools()).tools
    assert "RECORDS" in database.description and "RULES" in policies.description
    assert database.input_schema["required"] == ["question"]


def test_a_records_question_goes_to_the_sql_desk(desks):
    text = use("ask_database", "How many gold cards are there?")
    assert desks == [("sql", "How many gold cards are there?")]
    assert "The answer is 88." in text and "high confidence" in text and "SQL: SELECT 88" in text


def test_a_rules_question_goes_to_the_docs_desk(desks):
    text = use("ask_policies", "Can I bring my dog?")
    assert desks == [("docs", "Can I bring my dog?")]
    assert "do not cover" in text


@pytest.mark.parametrize("tool, agent, desk", [("ask_database", "sql", "sql_worker"), ("ask_policies", "docs", "docs_worker")])
def test_our_raw_errors_stay_private(monkeypatch, tool, agent, desk):
    monkeypatch.setattr(mcp_server, desk, lambda question: make_reply(agent, question, "error", "secret path C:/bank"))
    assert use(tool, "How many gold cards are there?") == mcp_server.SORRY


def test_asking_for_an_action_tool_does_nothing(desks):
    result = talk(lambda assistant: assistant.call_tool("block_card", {"card_id": 100}))
    assert result.is_error and "Unknown tool" in result.content[0].text
    assert desks == []
