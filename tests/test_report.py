"""Tests for the report card, with a few hand-made result records (no AI, no database)."""

from src.evaluation.report import group_by, print_report, reviewer_numbers, score, wrong_but_high


def record(id, right, category="simple", confidence="high", review=True, status="answered"):
    """One fake result record, like the exam runner saves."""
    return {"id": id, "right": right, "category": category, "expect": "answer", "question": f"Question {id}?",
            "status": status, "reason": "same answer" if right else "different values",
            "confidence": confidence, "review_matches": review, "fixes": 0,
            "calls": 2, "tokens_in": 2000, "tokens_out": 400, "seconds": 1.5}


RESULTS = [
    record("A1", True),
    record("A2", False),                                   # wrong, sure about it, reviewer missed it
    record("A3", False, category="join", confidence="low", review=False),   # wrong, reviewer caught it
    record("A4", True, category="join", confidence="low", review=False),    # right, reviewer false alarm
    record("A5", True, category="refuse", confidence=None, review=None, status="refused"),
]


def test_score_counts_right_answers():
    assert score(RESULTS[:3]) == "1/3 (33%)"
    assert score([]) == "none"


def test_group_by_keeps_every_record():
    groups = group_by(RESULTS, "category")
    assert [r["id"] for r in groups["join"]] == ["A3", "A4"]
    assert sum(len(members) for members in groups.values()) == len(RESULTS)


def test_wrong_but_high_finds_confident_mistakes():
    assert wrong_but_high(RESULTS) == ["A2"]


def test_reviewer_numbers():
    assert reviewer_numbers(RESULTS) == {"reviewed": 4, "wrong": 2, "alarms": 2, "caught": 1}


def test_print_report_shows_the_main_numbers(capsys):
    print_report(RESULTS, "tiny_run1.json")
    shown = capsys.readouterr().out
    assert "Overall: 3/5 (60%) right" in shown
    assert "Wrong but HIGH: A2" in shown
    assert "Wrong answers it caught: 1 of 2" in shown
    assert "10 AI calls, 10,000 tokens in + 2,000 out" in shown
    assert "Q: Question A3?" in shown  # every wrong answer is listed, not only the HIGH ones