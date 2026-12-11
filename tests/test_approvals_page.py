"""Tests for the approvals page. Streamlit's own AppTest runs it without a browser; the practice bank is a fake."""

import pytest
from streamlit.testing.v1 import AppTest

from src.team.supervisor import WAITING

CASES = [
    {"case_id": "case-1", "question": "Block card 7, stolen.", "message": "Block card 7.", "problems": []},
    {"case_id": "case-2", "question": "Refund payment 101.", "message": "Refund ₹800.", "problems": ["ignored a field the AI added"]},
]
OLD = {"log_id": 1, "case_id": "case-0", "action": "block_card", "details": "{}", "decision": "rejected", "staff_name": "Asha",
       "staff_reason": "no proof", "decided_at": "2027-01-01 10:00:00"}


class FakeBank:
    """Two waiting cases and one old decision. calls lists every decision that was passed on."""

    def __init__(self):
        self.calls, self.cases, self.log = [], list(CASES), [OLD]

    def waiting(self):
        return list(self.cases)

    def decisions(self):
        return self.log

    def answer(self, case_id, answer):
        self.calls.append((case_id, answer["decision"], answer["staff_name"], answer["reason"]))
        if not answer["reason"]:
            return self.final(WAITING, "Block card 7.", ["The reason is missing."])
        self.cases = [case for case in self.cases if case["case_id"] != case_id]
        return self.final("done", f"The clerk: {answer['decision']}.")

    def final(self, status, answer, problems=()):
        return {"final": {"status": status, "answer": answer, "problems": list(problems)}}


def open_page(bank):
    app = AppTest.from_file("../app/approvals_page.py", default_timeout=30)
    app.session_state["bank"] = bank
    return app.run()


@pytest.fixture
def page():
    page = open_page(FakeBank())
    assert not page.exception
    return page


def decide(page, case_id, button, name="Priya", reason="client phoned"):
    page.text_input(key=f"name-{case_id}").input(name)
    page.text_input(key=f"reason-{case_id}").input(reason)
    page.button(key=f"{button}-{case_id}").click()
    page.run()


def test_the_page_shows_the_waiting_cases_and_the_log_and_decides_nothing_by_itself(page):
    assert [header.value for header in page.header] == ["Waiting for a decision (2)", "Decision log"]
    assert [text.value for text in page.text] == [
        "Asked: Block card 7, stolen.", "Proposal: Block card 7.", "Asked: Refund payment 101.", "Proposal: Refund ₹800."]
    assert [warning.value for warning in page.warning] == ["ignored a field the AI added"]
    assert page.dataframe[0].value["staff_reason"].tolist() == ["no proof"]
    assert page.session_state["bank"].calls == []


@pytest.mark.parametrize("button", ["approve", "reject"])
@pytest.mark.parametrize("case_id", ["case-1", "case-2"])
def test_each_button_answers_its_own_case_and_the_case_disappears(page, button, case_id):
    decide(page, case_id, button)
    assert page.session_state["bank"].calls == [(case_id, button, "Priya", "client phoned")]
    assert page.success[0].value == f"The clerk: {button}."
    assert page.header[0].value == "Waiting for a decision (1)"


def test_the_result_is_shown_only_once(page):
    decide(page, "case-1", "approve")
    page.run()
    assert not page.success
    assert len(page.session_state["bank"].calls) == 1


def test_a_missing_reason_is_shown_and_the_case_keeps_waiting(page):
    decide(page, "case-1", "approve", reason="")
    assert "The reason is missing." in [warning.value for warning in page.warning]
    assert page.header[0].value == "Waiting for a decision (2)"
    assert not page.success


def test_an_empty_desk_says_so():
    bank = FakeBank()
    bank.cases, bank.log = [], []
    page = open_page(bank)
    assert not page.exception and not page.dataframe
    assert page.markdown[0].value.startswith("Nothing is waiting.")
    assert page.markdown[1].value == "No decisions yet."
