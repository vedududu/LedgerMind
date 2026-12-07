"""Tests for the reply slip (no AI, no database)."""

import pytest

from src.team.reply import BadReplyError, make_reply, reply_to_text


def answered_slip(**changes):
    """A correctly filled answered slip; tests change one box at a time."""
    boxes = dict(agent="sql", question="How many loans?", status="answered", answer="  The bank has 682 loans.  ",
                 confidence="high", sources=["SQL: SELECT COUNT(*) FROM loans"])
    boxes.update(changes)
    return make_reply(**boxes)


def test_a_good_slip_has_every_box_filled():
    slip = answered_slip()
    assert slip == {
        "agent": "sql",
        "question": "How many loans?",
        "status": "answered",
        "answer": "The bank has 682 loans.",  # extra spaces trimmed
        "confidence": "high",
        "sources": ["SQL: SELECT COUNT(*) FROM loans"],
        "details": {},
    }


def test_a_cannot_answer_slip_needs_no_confidence_or_sources():
    slip = make_reply("docs", "Demat account age?", "cannot_answer", "The policies do not cover demat accounts.")
    assert slip["confidence"] is None
    assert slip["sources"] == []


@pytest.mark.parametrize(
    "changes, message_part",
    [
        ({"agent": "actions"}, "unknown agent"),          # not a worker yet (B4)
        ({"status": "done"}, "unknown status"),
        ({"answer": "   "}, "needs an answer sentence"),
        ({"confidence": None}, "needs a confidence"),
        ({"confidence": "very high"}, "needs a confidence"),
        ({"sources": []}, "sources"),
        ({"status": "cannot_answer"}, "only answered slips have a confidence"),
    ],
)
def test_a_badly_filled_slip_is_refused(changes, message_part):
    with pytest.raises(BadReplyError, match=message_part):
        answered_slip(**changes)


def test_two_slips_never_share_the_same_details_box():
    first = make_reply("docs", "q1", "cannot_answer", "No.")
    second = make_reply("docs", "q2", "cannot_answer", "No.")
    first["details"]["note"] = "only for the first slip"
    assert second["details"] == {}


def test_sources_are_copied_into_a_new_list():
    sources = ("Cards Policy > Who can get a card",)
    slip = answered_slip(agent="docs", sources=sources)
    assert slip["sources"] == ["Cards Policy > Who can get a card"]


def test_reply_to_text_shows_the_answer_and_every_source():
    text = reply_to_text(answered_slip(sources=["source one", "source two"]))
    assert text.splitlines() == [
        "[sql] answered (high confidence)",
        "Q: How many loans?",
        "A: The bank has 682 loans.",
        "   source: source one",
        "   source: source two",
    ]