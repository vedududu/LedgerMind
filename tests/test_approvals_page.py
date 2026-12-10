"""Tests for the approval page. Streamlit's own AppTest runs the page without a browser; the team is a fake."""

import sqlite3

import pytest
from streamlit.testing.v1 import AppTest

import src.actions.store as store
import src.team.supervisor as supervisor

CASES = [
    {"case_id": "case-1", "question": "Block card 7, stolen.", "message": "Block card 7.", "problems": []},
    {"case_id": "case-2", "question": "Refund payment 101.", "message": "Refund ₹800.", "problems": ["ignored a field the AI added"]},
]


@pytest.fixture
def page(tmp_path, monkeypatch):
    """The page with two waiting cases and one old decision. page.calls lists everything the team was asked."""
    path = tmp_path / "actions.db"
    old = sqlite3.connect(path)
    old.executescript(store.SCHEMA + "INSERT INTO approval_log VALUES "
                      "(1, 'case-0', 'block_card', '{}', 'rejected', 'Asha', 'no proof', '2027-01-01 10:00:00');")
    old.close()
    calls, waiting = [], list(CASES)

    def final(status, answer, problems=()):
        return {"final": {"status": status, "answer": answer, "problems": list(problems)}}

    def fake_ask(question):
        calls.append(("ask", question))
        return final("answered", "The answer is 88.")

    def fake_answer(case_id, answer):
        calls.append((case_id, answer["decision"], answer["staff_name"], answer["reason"]))
        if not answer["reason"]:
            return final(supervisor.WAITING, "Block card 7.", ["The reason is missing."])
        waiting[:] = [case for case in waiting if case["case_id"] != case_id]
        return final("done", f"The clerk: {answer['decision']}.")

    monkeypatch.setattr(store, "open_store", lambda: sqlite3.connect(path))
    monkeypatch.setattr(supervisor, "waiting_cases", lambda: list(waiting))
    monkeypatch.setattr(supervisor, "ask_supervisor", fake_ask)
    monkeypatch.setattr(supervisor, "answer_case", fake_answer)
    app = AppTest.from_file("../app/approvals_page.py", default_timeout=30).run()
    app.calls = calls
    return app


def decide(page, case_id, button, name="Priya", reason="client phoned"):
    page.text_input(key=f"name-{case_id}").input(name)
    page.text_input(key=f"reason-{case_id}").input(reason)
    page.button(key=f"{button}-{case_id}").click()
    page.run()


def test_the_page_shows_the_waiting_cases_and_the_log_and_decides_nothing_by_itself(page):
    assert not page.exception
    assert [header.value for header in page.header] == ["Waiting for a decision (2)", "Decision log"]
    assert [text.value for text in page.text] == [
        "Asked: Block card 7, stolen.", "Proposal: Block card 7.", "Asked: Refund payment 101.", "Proposal: Refund ₹800."]
    assert [warning.value for warning in page.warning] == ["ignored a field the AI added"]
    assert page.dataframe[0].value.values.tolist() == [
        ["2027-01-01 10:00:00", "case-0", "block_card", "rejected", "Asha", "no proof"]]
    assert page.calls == []


@pytest.mark.parametrize("button", ["approve", "reject"])
@pytest.mark.parametrize("case_id", ["case-1", "case-2"])
def test_each_button_answers_its_own_case_and_the_case_disappears(page, button, case_id):
    decide(page, case_id, button)
    assert page.calls == [(case_id, button, "Priya", "client phoned")]
    assert page.success[0].value == f"The clerk: {button}."
    assert page.header[0].value == "Waiting for a decision (1)"


def test_a_missing_reason_is_shown_and_the_case_keeps_waiting(page):
    decide(page, "case-1", "approve", reason="")
    assert "The reason is missing." in [warning.value for warning in page.warning]
    assert page.header[0].value == "Waiting for a decision (2)"
    assert not page.success


def test_a_question_goes_to_the_team_and_its_answer_is_shown_once(page):
    page.text_input[0].input("How many gold cards?")
    page.button(key="send").click()
    page.run()
    assert page.calls == [("ask", "How many gold cards?")]
    assert page.success[0].value == "The answer is 88."
    page.run()  # looking at the page again does not ask again, and the old answer is gone
    assert len(page.calls) == 1 and not page.success


def test_an_empty_question_is_not_sent(page):
    page.button(key="send").click()
    page.run()
    assert page.calls == []