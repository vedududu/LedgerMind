"""Report card: read one results file from the exam runner and print the numbers that matter.

Run it:  python -m src.evaluation.report evals/results/practice_run1.json
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

LEVELS = ["high", "medium", "low"]


def load_results(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score(records):
    """'7/8 (88%)': how many of these records were right."""
    if not records:
        return "none"
    right = sum(r["right"] for r in records)
    return f"{right}/{len(records)} ({right / len(records):.0%})"


def group_by(records, field):
    """Split the records into groups by one field, e.g. category -> {"simple": [...], "join": [...]}."""
    groups = defaultdict(list)
    for r in records:
        groups[r[field]].append(r)
    return dict(groups)


def wrong_but_high(records):
    """The worst kind of mistake: a wrong answer the agent was sure about."""
    return [r["id"] for r in records if r["confidence"] == "high" and not r["right"]]


def reviewer_numbers(records):
    """How useful was the reviewer? Counted only over the answers it actually reviewed."""
    reviewed = [r for r in records if r["review_matches"] is not None]
    alarms = [r for r in reviewed if r["review_matches"] is False]
    return {
        "reviewed": len(reviewed),
        "wrong": sum(not r["right"] for r in reviewed),
        "alarms": len(alarms),
        "caught": sum(not r["right"] for r in alarms),
    }


def print_report(records, name):
    print(f"REPORT CARD: {name} ({len(records)} questions)\n")
    print(f"Overall: {score(records)} right\n")

    for field, title in [("expect", "By what the question expects"), ("category", "By category")]:
        print(f"{title}:")
        for group, members in group_by(records, field).items():
            print(f"  {group:<10} {score(members)}")
        print()

    labelled = group_by([r for r in records if r["confidence"]], "confidence")
    print("Confidence labels (how many answers with each label were right):")
    for level in LEVELS:
        print(f"  {level:<10} {score(labelled.get(level, []))}")
    print(f"  Wrong but HIGH: {', '.join(wrong_but_high(records)) or 'none'}\n")

    rev = reviewer_numbers(records)
    print(f"Reviewer ({rev['reviewed']} answers reviewed):")
    print(f"  Wrong answers it caught: {rev['caught']} of {rev['wrong']}")
    print(f"  Alarms that were real:   {rev['caught']} of {rev['alarms']}\n")

    calls = sum(r["calls"] for r in records)
    tokens_in = sum(r["tokens_in"] for r in records)
    tokens_out = sum(r["tokens_out"] for r in records)
    seconds = sum(r["seconds"] for r in records)
    slowest = max(records, key=lambda r: r["seconds"])
    fixed = [r["id"] for r in records if r["fixes"]]
    crashed = [r["id"] for r in records if r["status"] == "crashed"]
    print("Cost and time:")
    print(f"  {calls} AI calls, {tokens_in:,} tokens in + {tokens_out:,} out")
    print(f"  {seconds:.0f} s in total, {seconds / len(records):.1f} s per question (slowest: {slowest['id']}, {slowest['seconds']} s)")
    print(f"  Self-fix loop used on: {', '.join(fixed) or 'none'}")
    print(f"  Crashed: {', '.join(crashed) or 'none'}\n")

    wrong = [r for r in records if not r["right"]]
    print("Wrong answers:" if wrong else "Wrong answers: none")
    for r in wrong:
        print(f"  {r['id']}  {r['category']:<8} {r['reason']}")
        print(f"       Q: {r['question']}")


if __name__ == "__main__":
    results_file = Path(sys.argv[1])
    print_report(load_results(results_file), results_file.name)