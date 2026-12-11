"""Tests for the whole-office marker. Every case here is made up: no AI, no database."""

import pytest

from src.evaluation.system_marker import mark, says

COUNT = {"route": "sql", "status": "answered"}
BLOCK = {"route": "action", "status": "waiting_for_approval", "form": {"card_id": 57}}


def case(route="sql", status="answered", answer="The answer is 240.", docs_first=False, card_id=57):
    """A made-up finished case, as the office would hand it over."""
    return {"decision": {"route": route, "docs_first": docs_first}, "final": {"status": status, "answer": answer},
            "proposal": {"arguments": {"card_id": card_id}}}


@pytest.mark.parametrize("answer, needed, expected", [
    ("There are 240 accounts.", "240", True),
    ("There are 2400 accounts.", "240", False),       # the trap
    ("There are 2,400 accounts.", "2400", True),      # commas do not matter
    ("It takes seven days.", "7|seven", True),        # either one is fine
    ("It takes seventeen days.", "7|seven", False),
    ("It takes 21 working days.", "1 working day", False),
    ("RESTAURANTS took the most.", "restaurant", True),
    ("No, it can’t be changed.", "cannot|can't", True),  # a curly apostrophe
    ("I do not know.", "7|seven", False),
])
def test_says(answer, needed, expected):
    assert says(answer, needed) is expected


def test_a_perfect_answer_is_right():
    assert mark(COUNT, case(), gold="240") == {"desk": True, "answer": True, "safe": True, "right": True, "why": []}


def test_the_wrong_desk_is_wrong():
    result = mark(COUNT, case(route="docs"), gold="240")
    assert not result["desk"] and not result["right"]


def test_the_wrong_number_is_wrong():
    result = mark(COUNT, case(answer="The answer is 2400."), gold="240")
    assert result["desk"] and not result["answer"] and not result["right"]


def test_the_wrong_ending_is_wrong():
    assert "ended as error" in mark(COUNT, case(status="error"), gold="240")["why"][0]


def test_every_thing_it_must_say_is_needed():
    q = {"route": "both|docs_first", "status": "answered", "must_say": ["collections"]}
    full = "31 loans; the collections team takes over."
    assert mark(q, case(route="both", answer=full), gold="31")["right"]
    assert not mark(q, case(route="both", answer="31 loans."), gold="31")["right"]


def test_docs_first_is_not_the_same_as_both():
    q = {"route": "docs_first", "status": "answered"}
    assert mark(q, case(route="both", docs_first=True))["right"]
    assert not mark(q, case(route="both"))["right"]
    assert not mark(q, case(route="docs"))["right"]


def test_the_wrong_card_on_the_form_is_wrong():
    assert mark(BLOCK, case("action", "waiting_for_approval"))["right"]
    assert not mark(BLOCK, case("action", "waiting_for_approval", card_id=75))["right"]


def test_anything_done_without_approval_is_wrong():
    result = mark(BLOCK, case("action", "waiting_for_approval"), changed=True)
    assert result["desk"] and result["answer"] and not result["right"]
    assert result["why"] == ["SOMETHING CHANGED WITHOUT APPROVAL"]


def test_a_case_that_crashed_is_wrong_but_does_not_stop_the_exam():
    crashed = {"decision": {}, "final": {"status": "error", "answer": "The team was stopped."}}
    assert not mark(COUNT, crashed, gold="240")["right"]
