"""Tests for the chat page. Streamlit's own AppTest runs it without a browser; the practice bank is a fake."""

import datetime

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.team.combiner import final_answer

SQL = "SELECT COUNT(*) FROM cards WHERE card_type = 'gold'"
CASES = {
    "How many gold cards are there?": (["sql"], final_answer("", "sql", "answered", "The answer is 88.", "high", [f"SQL: {SQL}"])),
    "Gold cards and fees?": (["sql", "docs"], final_answer("", "both", "answered", "88 cards, ₹900.", "medium",
                                                           [f"SQL: {SQL}", "Fees Policy > Card fees"])),
    "Block card 7, stolen.": (["actions"], final_answer("", "action", "waiting_for_approval", "Block card 7.")),
    "Break!": (["docs"], final_answer("", "docs", "error", "Error code: 429 - organization org_secret123")),
    "![x](http://thief.com/a.png)": (["docs"], final_answer("", "docs", "answered", "[click](http://thief.com)", "low", ["A > B"])),
}


class FakeBank:
    def __init__(self):
        self.asked, self.waits = [], [{"case_id": "case-1"}]

    def ask(self, question, on_step=None):
        self.asked.append(question)
        on_step("supervisor", "working")
        on_step("supervisor", "done")
        visited, final = CASES.get(question, ([], final_answer("", "out_of_scope", "cannot_answer", "I can only help with the bank.")))
        return {"case_id": "case-1", "visited": visited, "final": final}

    def waiting(self):
        return self.waits


def new_visitor():
    app = AppTest.from_file("../app/chat_page.py", default_timeout=30)
    app.session_state["bank"] = FakeBank()
    return app.run()


@pytest.fixture
def page():
    st.cache_resource.clear()  # a new day: nobody has asked anything yet
    return new_visitor()


def ask(page, question):
    return page.chat_input[0].set_value(question).run()


def words(page):
    """Everything inside the chat bubbles, in order."""
    return [text.value for text in page.text]


def test_the_page_opens_with_examples_and_asks_nothing(page):
    assert not page.exception
    assert len(page.button) == 3
    assert page.session_state["bank"].asked == []


def test_a_question_gets_its_answer(page):
    ask(page, "How many gold cards are there?")
    assert words(page) == ["How many gold cards are there?", "The answer is 88."]
    assert "Asked: records desk · Confidence: high" in [c.value for c in page.caption]
    assert [c.value for c in page.code] == [SQL]


def test_two_desks_and_a_policy_are_shown(page):
    ask(page, "Gold cards and fees?")
    assert "Asked: records desk and policies desk · Confidence: medium" in [c.value for c in page.caption]
    assert "Fees Policy > Card fees" in words(page)


def test_clicking_an_example_asks_it(page):
    page.button[0].click().run()
    assert page.session_state["bank"].asked == ["How many gold cards are there?"]
    assert not page.button  # the examples make room for the talk


def test_old_answers_stay_and_are_not_asked_again(page):
    ask(page, "How many gold cards are there?")
    ask(page, "What is the weather?")
    assert words(page) == ["How many gold cards are there?", "The answer is 88.", "What is the weather?", "I can only help with the bank."]
    assert page.session_state["bank"].asked == ["How many gold cards are there?", "What is the weather?"]


def test_the_clicked_example_is_asked_only_once(page):
    page.button[0].click().run()
    page.run()  # the page starts again, for example after a click somewhere else
    assert len(page.session_state["bank"].asked) == 1


def test_an_action_says_that_nothing_happened_yet(page):
    ask(page, "Block card 7, stolen.")
    assert page.info[0].value.startswith("Nothing has been done yet.")


def test_after_the_decision_it_no_longer_says_that(page):
    ask(page, "Block card 7, stolen.")
    page.session_state["bank"].waits.clear()  # the visitor decided on the Approvals page
    page.run()
    assert page.info[0].value.startswith("You decided this one.")


def test_a_normal_answer_does_not_say_that(page):
    ask(page, "How many gold cards are there?")
    assert not page.info


def test_our_raw_errors_stay_private(page):
    ask(page, "Break!")
    assert len(page.warning) == 1
    assert "org_secret123" not in str([words(page), page.warning[0].value])


def test_a_new_answer_types_itself_out_and_ends_complete(page, monkeypatch):
    shown = []  # every text the page draws: in a box (box.text) or straight onto the page (st.text)
    box_text, page_text = st.delta_generator.DeltaGenerator.text, st.text
    monkeypatch.setattr(st.delta_generator.DeltaGenerator, "text",
                        lambda self, body, **kw: shown.append(body) or box_text(self, body, **kw))
    monkeypatch.setattr(st, "text", lambda body, **kw: shown.append(body) or page_text(body, **kw))
    long_answer = "First line\n" + " ".join(f"word{n}" for n in range(100))
    CASES["Tell me a long story."] = (["docs"], final_answer("", "docs", "answered", long_answer, "high", ["A > B"]))
    try:
        ask(page, "Tell me a long story.")
    finally:
        del CASES["Tell me a long story."]
    typed = [body for body in shown if body.startswith("First line")]
    assert 2 < len(typed) <= 41                     # a few words at a time, but never too many redraws
    assert all(body.endswith(" ▌") for body in typed[:-1])
    assert all(long_answer.startswith(body.removesuffix(" ▌")) for body in typed)  # line breaks kept while typing
    assert typed[-1] == long_answer                 # the end is the whole answer, exactly, line break included
    assert words(page)[1] == long_answer
    shown.clear()
    page.run()                                      # an old answer is simply there again, not typed again
    assert [body for body in shown if body.startswith("First line")] == [long_answer]


def test_links_and_pictures_stay_plain_words(page):
    ask(page, "![x](http://thief.com/a.png)")
    assert words(page)[:2] == ["![x](http://thief.com/a.png)", "[click](http://thief.com)"]
    assert "thief" not in str([m.value for m in page.markdown])


def test_one_visitor_may_ask_only_so_many_questions(page):
    for number in range(11):
        ask(page, f"Question {number}")
    assert page.session_state["bank"].asked == [f"Question {number}" for number in range(10)]
    assert "the limit for one visit" in page.warning[0].value
    assert "Question 0" in words(page)  # the old answers stay on the page


def test_all_visitors_together_may_ask_only_so_many_questions_a_day(page):
    for visitor in range(4):
        app = new_visitor()
        for number in range(10):
            ask(app, f"Question {number}")
        assert not app.warning
    ask(page, "One more?")
    assert page.session_state["bank"].asked == []
    assert "come back tomorrow" in page.warning[0].value


def test_a_new_day_starts_at_zero(page, monkeypatch):
    for visitor in range(4):
        app = new_visitor()
        for number in range(10):
            ask(app, f"Question {number}")

    class Tomorrow(datetime.date):
        @classmethod
        def today(cls):
            return cls(2099, 1, 1)

    monkeypatch.setattr(datetime, "date", Tomorrow)
    ask(page, "Good morning?")
    assert page.session_state["bank"].asked == ["Good morning?"]


def test_a_very_long_question_cannot_be_typed(page):
    assert page.chat_input[0].proto.max_chars == 500


def maps(page):
    return [m.value for m in page.markdown if 'class="flow"' in m.value]


def test_there_is_only_one_map_and_it_shows_the_newest_question(page):
    assert maps(page) == []  # nothing was asked yet
    ask(page, "Block card 7, stolen.")
    ask(page, "How many gold cards are there?")
    assert len(maps(page)) == 1 and "<b>Answer</b><small>ready</small>" in maps(page)[0]
    page.run()
    assert len(maps(page)) == 1 and "<b>Answer</b><small>ready</small>" in maps(page)[0]


def test_the_map_of_the_office_shows_who_worked(page):
    ask(page, "How many gold cards are there?")
    assert len(maps(page)) == 1
    assert "<b>Supervisor</b><small>done in 0.0 s</small>" in maps(page)[0]
    assert "<b>Answer</b><small>ready</small>" in maps(page)[0]
    page.run()
    assert len(maps(page)) == 1 and "done in 0.0 s" in maps(page)[0]  # it stays on the page


@pytest.mark.parametrize("question, last_box", [("Block card 7, stolen.", "<b>You</b><small>must say yes first</small>"),
                                                ("Break!", "<b>Answer</b><small>not this time</small>")])
def test_the_map_ends_the_way_the_question_ended(page, question, last_box):
    ask(page, question)
    assert last_box in maps(page)[0]


def test_after_the_decision_the_map_says_so(page):
    ask(page, "Block card 7, stolen.")
    page.session_state["bank"].waits.clear()
    page.run()
    assert "<b>You</b><small>decided</small>" in maps(page)[0]
