"""Tests for the team graph. Fake workers fill in the slips: no database, no search models, no Groq."""

from src.team.reply import make_reply
from src.team.team_graph import ask_team, build_team_graph


def fake_workers():
    """Two fake workers that write down every question they receive, so tests can see who was asked what."""
    asked = []

    def sql(question):
        asked.append(("sql", question))
        return make_reply("sql", question, "answered", "The answer is 682 (loans).", "high", ["SQL: SELECT ..."])

    def docs(question):
        asked.append(("docs", question))
        return make_reply("docs", question, "cannot_answer", "The bank's policies do not cover this question.")

    return sql, docs, asked


def test_the_question_visits_the_sql_desk_then_the_docs_desk():
    sql, docs, asked = fake_workers()
    ask_team("How many loans?", app=build_team_graph(sql=sql, docs=docs))
    assert asked == [("sql", "How many loans?"), ("docs", "How many loans?")]


def test_both_slips_are_kept_in_desk_order():
    sql, docs, _ = fake_workers()
    slips = ask_team("How many loans?", app=build_team_graph(sql=sql, docs=docs))
    assert [s["agent"] for s in slips] == ["sql", "docs"]  # the docs slip did NOT overwrite the SQL slip
    assert [s["status"] for s in slips] == ["answered", "cannot_answer"]
    assert slips[0]["answer"] == "The answer is 682 (loans)."


def test_an_error_slip_at_one_desk_does_not_stop_the_next_desk():
    _, docs, asked = fake_workers()

    def broken_sql(question):
        return make_reply("sql", question, "error", "The SQL agent failed: database is locked")

    slips = ask_team("How many loans?", app=build_team_graph(sql=broken_sql, docs=docs))
    assert [s["status"] for s in slips] == ["error", "cannot_answer"]
    assert asked == [("docs", "How many loans?")]


def test_each_question_starts_with_an_empty_tray():
    sql, docs, _ = fake_workers()
    app = build_team_graph(sql=sql, docs=docs)
    ask_team("First question?", app=app)
    slips = ask_team("Second question?", app=app)
    assert [s["question"] for s in slips] == ["Second question?", "Second question?"]


def test_the_diagram_shows_the_fixed_route():
    sql, docs, _ = fake_workers()
    diagram = build_team_graph(sql=sql, docs=docs).get_graph().draw_mermaid()
    assert "__start__ --> sql_desk" in diagram
    assert "sql_desk --> docs_desk" in diagram
    assert "docs_desk --> __end__" in diagram