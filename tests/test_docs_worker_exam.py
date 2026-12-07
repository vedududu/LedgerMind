"""Tests for the docs worker exam. A fake worker returns chosen slips: no search models, no Groq."""

import pytest

from src.evaluation.docs_worker_exam import grade, print_report, run_worker_exam
from src.team.reply import make_reply

FOUND = {"id": "DP05", "category": "direct", "expect": "found", "chunks": ["card_disputes_and_refunds-02"],
         "question": "Within how many days must a card payment dispute be raised?"}
NOT_FOUND = {"id": "DP21", "category": "not_covered", "expect": "not_found", "question": "Gold card interest rate?"}


def answered(cited, confidence="high"):
    return make_reply("docs", "q", "answered", "Within 60 days.", confidence, ["Some Policy > Some section"],
                      details={"used_ids": cited, "best_score": 9.0, "problems": []})


def not_covered():
    return make_reply("docs", "q", "cannot_answer", "The policies do not cover this.", details={"best_score": -8.0})


def clarify():
    return make_reply("docs", "q", "needs_clarification", "Which card do you mean?")


def error():
    return make_reply("docs", "q", "error", "The answer writer failed: timeout")


@pytest.mark.parametrize(
    "question, slip, right, reason_part",
    [
        (FOUND, answered(["card_disputes_and_refunds-02"]), True, "right section"),
        (FOUND, answered(["cards-03", "card_disputes_and_refunds-02"]), True, "right section"),  # one right one is enough
        (FOUND, answered(["cards-03"]), False, "wrong section"),
        (FOUND, not_covered(), False, "do cover it"),
        (NOT_FOUND, not_covered(), True, "as it should"),
        (NOT_FOUND, answered(["cards-03"]), False, "should say not covered, but the slip says answered"),
        (NOT_FOUND, clarify(), False, "slip says needs_clarification"),  # only a clear "not covered" counts
        (FOUND, error(), False, "error"),
        (NOT_FOUND, error(), False, "error"),  # an error is never a correct "no"
    ],
)
def test_grade(question, slip, right, reason_part):
    got_right, reason = grade(question, slip)
    assert got_right is right
    assert reason_part in reason


def test_run_worker_exam_records_what_happened_and_the_cost():
    def fake_worker(question, usage_log=None):
        if "interest" in question:
            return not_covered()  # stopped by the gate: no AI call
        usage_log.append({"in": 700, "out": 100})
        return answered(["card_disputes_and_refunds-02"])

    records = run_worker_exam([FOUND, NOT_FOUND], worker=fake_worker)
    first, second = records
    assert (first["id"], first["right"], first["calls"], first["tokens_in"]) == ("DP05", True, 1, 700)
    assert first["cited_ids"] == ["card_disputes_and_refunds-02"]
    assert (second["id"], second["right"], second["calls"], second["cited_ids"]) == ("DP21", True, 0, [])


def test_the_report_shows_scores_confidence_cost_and_mistakes(capsys):
    def fake_worker(question, usage_log=None):
        usage_log.append({"in": 700, "out": 100})
        return answered(["cards-03"], confidence="medium")  # wrong section for FOUND, and NOT_FOUND should be refused

    print_report(run_worker_exam([FOUND, NOT_FOUND], worker=fake_worker), "fake.json")
    out = capsys.readouterr().out
    assert "TOTAL        0/2 (0%)" in out
    assert "medium  0/2 (0%)" in out
    assert "AI calls: 2 for 2 questions (0 stopped by the gate for free)" in out
    assert "Mistakes (2):" in out
    assert "wrong section" in out and "should say not covered" in out