"""Retrieval exam for the policy search: does the right chunk come back, and does the gate say "I don't know" when it should?

Each question says what search SHOULD do ("expect"):
    found      - the policies answer it; "chunks" lists the chunk ids that hold the answer
    not_found  - the policies do not cover it; the gate should stop it

Run it:  python -m src.evaluation.docs_exam evals/docs_practice.json
         python -m src.evaluation.docs_exam evals/docs_practice.json --choose-gate   (practice set ONLY)
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from src.docs_agent.chunker import load_chunks
from src.docs_agent.search import GATE, search_policies

EXPECTS = {"found", "not_found"}
RESULTS_DIR = Path(__file__).resolve().parents[2] / "evals" / "results"


def load_docs_questions(path, chunk_ids):
    """Read a question set and stop with a clear error if any question is badly written."""
    questions = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for q in questions:
        for key in ("id", "category", "question", "expect"):
            if not q.get(key):
                raise ValueError(f"Question {q.get('id', '?')} has no '{key}'.")
        if q["id"] in seen:
            raise ValueError(f"Question id {q['id']} is used twice.")
        seen.add(q["id"])
        if q["expect"] not in EXPECTS:
            raise ValueError(f"Question {q['id']}: expect must be one of {sorted(EXPECTS)}, not '{q['expect']}'.")
        if (q["expect"] == "found") != bool(q.get("chunks")):
            raise ValueError(f"Question {q['id']}: a 'found' question needs chunks, and only those may have them.")
        unknown = set(q.get("chunks", [])) - set(chunk_ids)
        if unknown:
            raise ValueError(f"Question {q['id']}: no chunk called {sorted(unknown)}.")
    return questions


def first_right_rank(chunk_ids, right_chunks):
    """Place (1 = top) of the first right chunk in the search results, or None if none came back."""
    for rank, chunk_id in enumerate(chunk_ids, start=1):
        if chunk_id in right_chunks:
            return rank
    return None


def run_docs_exam(questions, search=search_policies):
    """Search every question once and record what came back. No gate yet: we keep the best score instead."""
    records = []
    for q in questions:
        result = search(q["question"])
        top = [chunk["id"] for chunk in result["chunks"]]
        records.append({
            "id": q["id"],
            "category": q["category"],
            "expect": q["expect"],
            "question": q["question"],
            "right_chunks": q.get("chunks", []),
            "top": top,
            "rank": first_right_rank(top, q.get("chunks", [])),
            "best_score": result["best_score"],
        })
    return records


def hits_at(records, k):
    """How many 'found' questions have a right chunk in the top k: (hits, total)."""
    found = [r for r in records if r["expect"] == "found"]
    return sum(r["rank"] is not None and r["rank"] <= k for r in found), len(found)


def gate_decisions(records, gate):
    """With this gate: (found questions let through, not_found questions stopped)."""
    let_through = sum(r["best_score"] >= gate for r in records if r["expect"] == "found")
    stopped = sum(r["best_score"] < gate for r in records if r["expect"] == "not_found")
    return let_through, stopped


def choose_gate(records):
    """Try a gate in every gap between two best scores; keep the most right decisions (a tie goes to the LOWER gate)."""
    scores = sorted({r["best_score"] for r in records})
    candidates = [scores[0] - 1] + [round((a + b) / 2, 2) for a, b in zip(scores, scores[1:])]
    return max(candidates, key=lambda gate: (sum(gate_decisions(records, gate)), -gate))


def fraction(part, whole):
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "none"


def print_report(records, name, gate):
    """Print the exam's numbers: hit@k overall and by category, then how the gate decides."""
    print(f"Retrieval exam: {name} ({len(records)} questions, gate {gate})")
    print("\nRight chunk in the top k (questions the policies answer):")
    groups = defaultdict(list)
    for r in records:
        if r["expect"] == "found":
            groups[r["category"]].append(r)
    for label, group in [("all", records)] + sorted(groups.items()):
        cells = "  ".join(f"hit@{k} {fraction(*hits_at(group, k)):<12}" for k in (1, 3, 5))
        print(f"  {label:<9} {cells}")
    let_through, stopped = gate_decisions(records, gate)
    found = sum(r["expect"] == "found" for r in records)
    print(f"\nThe gate at {gate}:")
    print(f"  questions the policies answer, let through:  {fraction(let_through, found)}")
    print(f"  questions they don't cover, stopped:         {fraction(stopped, len(records) - found)}")
    print(f"  right decisions:                             {fraction(let_through + stopped, len(records))}")
    print("\nNot ranked first (found questions):")
    for r in records:
        if r["expect"] == "found" and r["rank"] != 1:
            print(f"  {r['id']}  {r['category']:<9} rank {r['rank'] or '-'}  best {r['best_score']:6.2f}  top {r['top'][:2]}")
            print(f"        Q: {r['question']}")
    print("\nWrong gate decisions:")
    for r in records:
        if (r["expect"] == "found") != (r["best_score"] >= gate):
            print(f"  {r['id']}  {r['expect']:<9} best {r['best_score']:6.2f}  Q: {r['question']}")


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evals/docs_practice.json")
    questions = load_docs_questions(path, [c["id"] for c in load_chunks()])
    records = run_docs_exam(questions)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{path.stem}_results.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print_report(records, path.name, GATE)
    if "--choose-gate" in sys.argv:
        best = choose_gate(records)
        let_through, stopped = gate_decisions(records, best)
        print(f"\nBest gate for this set: {best}  ({let_through + stopped}/{len(records)} right decisions)")
    print(f"\nSaved: {out}")