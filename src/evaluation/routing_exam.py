"""The routing exam: does the supervisor send each question to the right desk(s)?

The six routes:
    sql           needs numbers from the bank's database
    docs          needs the bank's own rules (the policy documents)
    both          needs numbers AND rules
    clarify       too vague to answer safely: ask the person a question back
    out_of_scope  not about LedgerMind Demo Bank's own data or rules
    action        a request to DO something (block a card, refund a payment): the actions desk proposes it

Grading rule, fixed BEFORE the run: a question is right only if the router chose exactly its route.
(Falling back to "both" for a one-desk question counts as wrong: it works, but it wastes a desk.)
Only the router is asked, not the workers: about 1 small Groq call per question.

Run it:  python -m src.evaluation.routing_exam evals/routing_practice.json
         python -m src.evaluation.routing_exam evals/routing_action_practice.json
The held-out files are refused unless you add --final (each is run once, in B6).
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from src.evaluation.docs_exam import RESULTS_DIR, fraction
from src.team.router import route_question

ROUTES = ("sql", "docs", "both", "clarify", "out_of_scope", "action")
KINDS = ("plain", "tricky")  # tricky = has a trap word, such as "how many" in a rules question

def load_routing_questions(path):
    """Read a routing question set and stop with a clear error if any question is badly written."""
    questions = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for q in questions:
        for key in ("id", "route", "kind", "question"):
            if not str(q.get(key, "")).strip():
                raise ValueError(f"Question {q.get('id', '?')} has no '{key}'.")
        if q["id"] in seen:
            raise ValueError(f"Question id {q['id']} is used twice.")
        seen.add(q["id"])
        if q["route"] not in ROUTES:
            raise ValueError(f"Question {q['id']}: route must be one of {ROUTES}, not '{q['route']}'.")
        if q["kind"] not in KINDS:
            raise ValueError(f"Question {q['id']}: kind must be one of {KINDS}, not '{q['kind']}'.")
    return questions


def run_routing_exam(questions, route=route_question):
    """Ask the router every question and keep a record of what it decided."""
    records = []
    for number, q in enumerate(questions, start=1):
        usage, start = [], time.perf_counter()
        chosen = route(q["question"], usage_log=usage)
        records.append({
            "id": q["id"], "kind": q["kind"], "question": q["question"],
            "expected": q["route"], "got": chosen["route"], "right": chosen["route"] == q["route"],
            "reason": chosen["reason"], "sql_question": chosen["sql_question"], "docs_question": chosen["docs_question"],
            "clarifying_question": chosen["clarifying_question"], "problems": chosen["problems"],
            "tokens_in": sum(u["in"] for u in usage), "tokens_out": sum(u["out"] for u in usage),
            "seconds": round(time.perf_counter() - start, 1),
        })
        print(f"  {number}/{len(questions)} {q['id']}: {'right' if records[-1]['right'] else 'WRONG'}", flush=True)
    return records


def print_report(records, name):
    """The report card: score per route and per kind, what each route was mistaken for, cost, every mistake."""
    print(f"\n=== Routing exam: {name} ===")
    for route in ROUTES:
        marks = [r["right"] for r in records if r["expected"] == route]
        print(f"  {route:<13} {fraction(sum(marks), len(marks))}")
    print(f"  {'TOTAL':<13} {fraction(sum(r['right'] for r in records), len(records))}")
    for kind in KINDS:
        marks = [r["right"] for r in records if r["kind"] == kind]
        print(f"  {kind + ' questions':<16} {fraction(sum(marks), len(marks))}")

    print("\nWhat the router chose (rows: the right route, columns: its choice):")
    print(" " * 15 + "".join(f"{route[:8]:>9}" for route in ROUTES))
    for expected in ROUTES:
        counts = Counter(r["got"] for r in records if r["expected"] == expected)
        print(f"  {expected:<13}" + "".join(f"{counts[got] or '.':>9}" for got in ROUTES))

    tokens_in, tokens_out = sum(r["tokens_in"] for r in records), sum(r["tokens_out"] for r in records)
    problems = sum(bool(r["problems"]) for r in records)
    print(f"\nCost: {tokens_in:,} tokens in + {tokens_out:,} out for {len(records)} questions"
          f" · replies the code had to fix: {problems}")

    wrong = [r for r in records if not r["right"]]
    print(f"\nMistakes ({len(wrong)}):")
    for r in wrong:
        print(f"  {r['id']} [{r['kind']}] {r['question']}\n      should be {r['expected']}, got {r['got']}: {r['reason']}")

    print("\nHow 'both' questions were split (read them: does each part make sense alone?):")
    for r in records:
        if r["got"] == "both":
            print(f"  {r['id']} sql:  {r['sql_question']}\n       docs: {r['docs_question']}")
    print("\nQuestions asked back:")
    for r in records:
        if r["got"] == "clarify":
            print(f"  {r['id']} {r['clarifying_question']}")


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evals/routing_practice.json")
    if "heldout" in path.name and "--final" not in sys.argv:
        sys.exit("This is the held-out set. It is run once, in B6. Add --final only for that run.")
    questions = load_routing_questions(path)
    records = run_routing_exam(questions)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{path.stem}_results.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print_report(records, path.name)
    print(f"\nSaved: {out}")