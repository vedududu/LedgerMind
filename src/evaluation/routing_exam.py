"""The routing exam: does the supervisor send each question to the right desk(s)?

Step 3.2 holds the question files and their loader; the exam itself is added in step 3.4.
The five routes:
    sql           needs numbers from the bank's database
    docs          needs the bank's own rules (the policy documents)
    both          needs numbers AND rules
    clarify       too vague to answer safely: ask the person a question back
    out_of_scope  not about LedgerMind Demo Bank's own data or rules

Run it:  python -m src.evaluation.routing_exam evals/routing_practice.json   (counts only, no AI)
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROUTES = ("sql", "docs", "both", "clarify", "out_of_scope")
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


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evals/routing_practice.json")
    questions = load_routing_questions(path)
    print(f"{path.name}: {len(questions)} questions")
    for route in ROUTES:
        kinds = Counter(q["kind"] for q in questions if q["route"] == route)
        print(f"  {route:<13} {sum(kinds.values()):>3}   (plain {kinds['plain']}, tricky {kinds['tricky']})")