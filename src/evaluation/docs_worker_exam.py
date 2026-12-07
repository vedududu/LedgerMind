"""The docs worker's exam: does it answer covered questions from a right section, and say "not covered" for the rest?

Uses the same question files as the retrieval exam (B0). The grading rules are fixed BEFORE the run:
    found question      -> right if the slip is "answered" AND it cites at least one of the question's right sections
    not_found question  -> right if the slip is "cannot_answer"
    an "error" slip     -> always wrong
The wording of each answer is not graded by code: the report prints every answer for a person to read.

Run it:  python -m src.evaluation.docs_worker_exam evals/docs_practice.json   (about 1 Groq call per question)
The held-out file is refused unless you add --final (it is run once, in B6).
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

from src.docs_agent.chunker import load_chunks
from src.evaluation.docs_exam import RESULTS_DIR, fraction, load_docs_questions
from src.team.docs_worker import docs_worker


def grade(question, slip):
    """Right or wrong, with a short reason, using the fixed rules above."""
    if slip["status"] == "error":
        return False, f"error: {slip['answer']}"
    if question["expect"] == "not_found":
        if slip["status"] == "cannot_answer":
            return True, "said not covered, as it should"
        return False, f"should say not covered, but the slip says {slip['status']}"
    if slip["status"] != "answered":
        return False, "said not covered, but the policies do cover it"
    cited = slip["details"].get("used_ids", [])
    if set(cited) & set(question["chunks"]):
        return True, "answered from a right section"
    return False, f"answered from the wrong section(s): {cited}"


def run_worker_exam(questions, worker=docs_worker):
    """Ask the worker every question and keep a record of what happened."""
    records = []
    for number, q in enumerate(questions, start=1):
        usage, start = [], time.perf_counter()
        slip = worker(q["question"], usage_log=usage)
        right, reason = grade(q, slip)
        records.append({
            "id": q["id"], "category": q["category"], "expect": q["expect"], "question": q["question"],
            "status": slip["status"], "right": right, "reason": reason, "answer": slip["answer"],
            "confidence": slip["confidence"], "sources": slip["sources"],
            "cited_ids": slip["details"].get("used_ids", []), "best_score": slip["details"].get("best_score"),
            "problems": slip["details"].get("problems", []),
            "calls": len(usage), "tokens_in": sum(u["in"] for u in usage), "tokens_out": sum(u["out"] for u in usage),
            "seconds": round(time.perf_counter() - start, 1),
        })
        print(f"  {number}/{len(questions)} {q['id']}: {'right' if right else 'WRONG'}", flush=True)
    return records


def print_report(records, name):
    """The report card: score by category, how trustworthy the confidence is, cost, every mistake, every answer."""
    print(f"\n=== Docs worker exam: {name} ===")
    by_category = defaultdict(list)
    for r in records:
        by_category[r["category"]].append(r["right"])
    for category, marks in by_category.items():
        print(f"  {category:<12} {fraction(sum(marks), len(marks))}")
    print(f"  {'TOTAL':<12} {fraction(sum(r['right'] for r in records), len(records))}")

    answered = [r for r in records if r["status"] == "answered"]
    print("\nConfidence of answered slips (how often was it right?):")
    for level in ("high", "medium", "low"):
        group = [r["right"] for r in answered if r["confidence"] == level]
        print(f"  {level:<7} {fraction(sum(group), len(group))}")

    calls = sum(r["calls"] for r in records)
    print(f"\nAI calls: {calls} for {len(records)} questions "
          f"({len(records) - calls} stopped by the gate for free) · tokens: "
          f"{sum(r['tokens_in'] for r in records):,} in + {sum(r['tokens_out'] for r in records):,} out")

    wrong = [r for r in records if not r["right"]]
    print(f"\nMistakes ({len(wrong)}):")
    for r in wrong:
        print(f"  {r['id']} [{r['category']}] {r['question']}\n      -> {r['reason']}\n      answer: {r['answer']}")

    print("\nEvery answer (read them: is the wording right?):")
    for r in records:
        print(f"  {r['id']} {r['status']:<13} {r['answer']}")


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evals/docs_practice.json")
    if "heldout" in path.name and "--final" not in sys.argv:
        sys.exit("This is the held-out set. It is run once, in B6. Add --final only for that run.")
    questions = load_docs_questions(path, [c["id"] for c in load_chunks()])
    records = run_worker_exam(questions)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{path.stem}_worker_results.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print_report(records, path.name)
    print(f"\nSaved: {out}")