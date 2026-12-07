"""Tests for the docs worker. A fake search and a fake answer writer stand in for B0 and the AI: no models, no Groq."""

import pytest

from src.team.docs_worker import NOT_IN_POLICIES, docs_worker, rate_confidence

CHUNKS = [
    {"id": "card_disputes_and_refunds-02", "title": "Card Disputes and Refunds Policy", "section": "The 60-day dispute window",
     "text": "...", "rerank_score": 9.07},
    {"id": "cards-04", "title": "Cards Policy", "section": "Payment limits", "text": "...", "rerank_score": -1.5},
]


def fake_search(found=True, chunks=CHUNKS):
    best = chunks[0]["rerank_score"] if chunks else None
    return lambda question: {"question": question, "found": found, "best_score": best, "chunks": chunks}


def fake_write(covered=True, answer="Within 60 days of the payment date.", used_ids=("card_disputes_and_refunds-02",), problems=()):
    calls = []

    def write(question, chunks, usage_log=None):
        calls.append(question)
        return {"covered": covered, "answer": answer if covered else "The policies do not cover this.",
                "used_ids": list(used_ids) if covered else [], "invented_ids": [], "problems": list(problems)}

    write.calls = calls
    return write


@pytest.mark.parametrize(
    "score, problems, confidence",
    [(9.07, [], "high"), (-1.5, [], "medium"), (9.07, ["cited a section that was not given: x"], "medium"),
     (-1.5, ["cited a section that was not given: x"], "low"), (0.0, [], "high")],
)
def test_rate_confidence(score, problems, confidence):
    assert rate_confidence(score, problems) == confidence


def test_a_covered_answer_becomes_an_answered_slip_citing_the_sections():
    slip = docs_worker("Dispute deadline?", search=fake_search(), write=fake_write())
    assert slip["agent"] == "docs"
    assert slip["status"] == "answered"
    assert slip["answer"] == "Within 60 days of the payment date."
    assert slip["confidence"] == "high"
    assert slip["sources"] == ["Card Disputes and Refunds Policy > The 60-day dispute window"]
    assert slip["details"]["best_score"] == 9.07
    assert [c["id"] for c in slip["details"]["chunks"]] == ["card_disputes_and_refunds-02", "cards-04"]


def test_confidence_uses_the_cited_section_not_just_the_best_one():
    slip = docs_worker("Payment limit?", search=fake_search(), write=fake_write(used_ids=["cards-04"]))
    assert slip["sources"] == ["Cards Policy > Payment limits"]
    assert slip["confidence"] == "medium"  # the cited section scored -1.5


def test_below_the_gate_means_not_covered_and_no_ai_call():
    write = fake_write()
    slip = docs_worker("What's the weather?", search=fake_search(found=False), write=write)
    assert slip["status"] == "cannot_answer"
    assert slip["answer"] == NOT_IN_POLICIES
    assert write.calls == []  # the AI was never asked


def test_the_writer_saying_not_covered_becomes_cannot_answer():
    slip = docs_worker("Gold card interest rate?", search=fake_search(), write=fake_write(covered=False))
    assert slip["status"] == "cannot_answer"
    assert slip["answer"] == "The policies do not cover this."
    assert slip["confidence"] is None
    assert slip["sources"] == []


def test_a_broken_search_becomes_an_error_slip():
    def broken_search(question):
        raise RuntimeError("the index is empty")

    slip = docs_worker("q", search=broken_search, write=fake_write())
    assert slip["status"] == "error"
    assert "the index is empty" in slip["answer"]


def test_a_broken_writer_becomes_an_error_slip():
    def broken_write(question, chunks, usage_log=None):
        raise ValueError("The AI's reply is not JSON")

    slip = docs_worker("q", search=fake_search(), write=broken_write)
    assert slip["status"] == "error"
    assert "not JSON" in slip["answer"]