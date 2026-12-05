"""Exam runner: ask the agent every question in a set, mark each answer, and save everything.

The results file is saved after EVERY question, so a crash or a rate limit loses nothing:
run the same command again and it carries on where it stopped (crashed questions are asked again).

Run it:  python -m src.evaluation.run_exam evals/practice.json run1
         python -m src.evaluation.run_exam evals/practice.json trial 3     (only the first 3 questions)
"""

import json
import sys
import time
from pathlib import Path

from src.evaluation.grading import grade
from src.evaluation.questions import load_questions, run_gold
from src.sql_agent.agent import ask_database
from src.sql_agent.schema_reader import DB_PATH, connect_read_only
from src.sql_agent.sql_writer import get_schema_text

RESULTS_DIR = Path(__file__).resolve().parents[2] / "evals" / "results"


def results_path(questions_path, run_name):
    """evals/practice.json + "run1" -> evals/results/practice_run1.json"""
    return RESULTS_DIR / f"{Path(questions_path).stem}_{run_name}.json"


def load_finished(path):
    """The records already in the results file, by question id. Crashed ones are left out, so they are asked again."""
    if not path.exists():
        return {}
    return {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8")) if r["status"] != "crashed"}


def mark_one(question, connection, db_path):
    """Ask the agent one question, mark the answer, and return a small record of what happened."""
    usage = []
    start = time.perf_counter()
    try:
        result = ask_database(question["question"], db_path=db_path, usage_log=usage)
    except Exception as error:  # a crash is recorded as a wrong answer instead of stopping the whole exam
        result = {"status": "crashed", "message": f"{type(error).__name__}: {error}"}
    seconds = time.perf_counter() - start

    gold = run_gold(connection, question["gold_sql"]) if question["expect"] == "answer" else None
    right, reason = grade(question["expect"], result, gold)
    table = result.get("table")
    review = result.get("review") or {}
    return {
        "id": question["id"],
        "category": question["category"],
        "expect": question["expect"],
        "question": question["question"],
        "status": result["status"],
        "right": right,
        "reason": reason,
        "sql": result.get("sql"),
        "message": result.get("message", ""),
        "answer_preview": table.head(5).values.tolist() if table is not None else None,
        "confidence": result.get("confidence"),
        "confidence_reasons": result.get("confidence_reasons", []),
        "review_matches": review.get("matches"),
        "fixes": len(result.get("errors_fixed", [])),
        "calls": len(usage),
        "tokens_in": sum(call["in"] for call in usage),
        "tokens_out": sum(call["out"] for call in usage),
        "seconds": round(seconds, 1),
    }


def run_exam(questions_path, run_name, limit=None, db_path=DB_PATH):
    """Ask every question not answered yet in this run, saving after each one. Returns the results path."""
    questions = load_questions(questions_path)[:limit]
    path = results_path(questions_path, run_name)
    finished = load_finished(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = connect_read_only(db_path)
    try:
        for q in questions:
            if q["id"] in finished:
                continue
            record = mark_one(q, connection, db_path)
            finished[q["id"]] = record
            in_order = [finished[x["id"]] for x in questions if x["id"] in finished]
            path.write_text(json.dumps(in_order, indent=2, default=str), encoding="utf-8")
            mark = "RIGHT" if record["right"] else "WRONG"
            print(f"{q['id']}  {mark}  {record['status']:<20} {record['reason']}  ({record['seconds']} s)")
    finally:
        connection.close()

    right = sum(r["right"] for r in finished.values())
    print(f"\n{right}/{len(finished)} right so far. Saved in {path}")
    return path


if __name__ == "__main__":
    questions_file = sys.argv[1]
    name = sys.argv[2]
    first = int(sys.argv[3]) if len(sys.argv) > 3 else None
    print("Building the schema text (only once)...")
    get_schema_text()
    run_exam(questions_file, name, limit=first)