"""Tests for the front door: the three pages together, as one visitor sees them. The practice bank is a fake."""

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.product import get_ready, practice_bank
from src.team.combiner import final_answer


class FakeBank:
    """Every question becomes a waiting card block."""
    opened = []  # every bank that was ever opened

    def __init__(self):
        self.cases, self.log = [], []
        FakeBank.opened.append(self)

    def ask(self, question, on_step=None):
        self.cases.append({"case_id": "case-1", "question": question, "message": "Block card 7.", "problems": []})
        return {"case_id": "case-1", "visited": ["actions"], "final": final_answer(question, "action", "waiting_for_approval", "Block card 7.")}

    def waiting(self):
        return list(self.cases)

    def answer(self, case_id, answer):
        self.cases.clear()
        self.log.append({"case_id": case_id, "decision": answer["decision"]})
        return {"case_id": case_id, "final": final_answer("", "action", "done", "Card 7 is now blocked.")}

    def decisions(self):
        return self.log

    @property
    def trace(self):
        return practice_bank.Path("no such notebook.db")


getting_ready = []  # every time the website got itself ready


@pytest.fixture
def site(monkeypatch):
    FakeBank.opened.clear()
    monkeypatch.setattr(practice_bank, "PracticeBank", FakeBank)
    monkeypatch.setattr(get_ready, "get_ready", lambda: getting_ready.append("now"))
    getting_ready.clear()
    st.cache_resource.clear()
    return AppTest.from_file("../streamlit_app.py", default_timeout=30).run()


def go_to(site, page):
    site.switch_page(f"app/{page}.py").run()
    assert not site.exception


@pytest.mark.parametrize("page, title", [("chat_page", "What would you like to know today?"), ("approvals_page", "Approvals"), ("trace_page", "Trace")])
def test_every_page_opens(site, page, title):
    go_to(site, page)
    assert site.title[0].value == title


def test_a_visitor_keeps_the_same_bank_on_every_page(site):
    go_to(site, "approvals_page")
    go_to(site, "trace_page")
    go_to(site, "chat_page")
    assert len(FakeBank.opened) == 1


def test_another_visitor_gets_another_bank(site):
    AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    assert len(FakeBank.opened) == 2
    assert getting_ready == ["now"]  # but the website gets ready only once, for everybody


def popup(site):
    return [link.proto.label for link in site.get("page_link")]


def test_a_popup_leads_to_the_approvals_page_while_something_waits(site):
    assert popup(site) == []
    site.chat_input[0].set_value("Block card 7, stolen.").run()
    assert popup(site) == ["**1** waiting for your yes"]
    go_to(site, "approvals_page")
    assert popup(site) == []  # you are already there
    site.session_state["bank"].cases.clear()  # decided
    go_to(site, "chat_page")
    assert popup(site) == []


def cards(site):
    return ["float" if 'class="hire float"' in m.value else "popup" for m in site.markdown if 'class="hire' in m.value]


def test_the_left_panel_tells_recruiters_what_this_is(site):
    panel = [m.value for m in site.markdown if 'class="side left"' in m.value]
    assert len(panel) == 1
    assert all(score in panel[0] for score in ["60/60", "43/44", "39/40", "20/20", "23/24", "0/10"])
    go_to(site, "trace_page")
    assert not [m.value for m in site.markdown if 'class="side left"' in m.value]


def test_the_card_for_recruiters_is_there_but_not_on_the_wide_trace_page(site):
    assert cards(site) == ["float"]  # no popup before the first answer
    site.chat_input[0].set_value("Block card 7, stolen.").run()
    assert cards(site) == ["float", "popup"]
    go_to(site, "approvals_page")
    assert cards(site) == ["float"]
    go_to(site, "trace_page")
    assert cards(site) == []


def test_the_whole_story_ask_then_approve_then_back_to_the_chat(site):
    site.chat_input[0].set_value("Block card 7, stolen.").run()
    assert site.info[0].value.startswith("Nothing has been done yet.")

    go_to(site, "approvals_page")
    assert site.header[0].value == "Waiting for a decision (1)"
    site.text_input(key="name-case-1").input("Priya")
    site.text_input(key="reason-case-1").input("client phoned")
    site.button(key="approve-case-1").click()
    site.run()
    assert site.success[0].value == "Card 7 is now blocked."

    go_to(site, "chat_page")
    assert site.info[0].value.startswith("You decided this one.")
