"""Exam questions: load a question set and run its answer key.

Each question says what the agent SHOULD do ("expect"):
    answer   - answer it; gold_sql is our own checked SQL that gives the right table
    refuse   - the database cannot answer it, or it asks to change data (refused or blocked both count)
    clarify  - it is too vague; the agent should ask back

Run it:  python -m src.evaluation.questions evals/practice.json
"""

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from src.sql_agent.schema_reader import connect_read_only

EXPECTS = {"answer", "refuse", "clarify"}


def load_questions(path):
    """Read a question set (a JSON list) and stop with a clear error if any question is badly written."""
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
        if (q["expect"] == "answer") != bool(q.get("gold_sql")):
            raise ValueError(f"Question {q['id']}: an 'answer' question needs gold_sql, and only those may have it.")
    return questions


def run_gold(connection, gold_sql):
    """Run our answer-key SQL and return the right table."""
    return pd.read_sql_query(gold_sql, connection)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "evals/practice.json"
    questions = load_questions(path)
    connection = connect_read_only()
    try:
        for q in questions:
            print(f"{q['id']}  [{q['category']}]  {q['question']}")
            if q["expect"] == "answer":
                gold = run_gold(connection, q["gold_sql"])
                print("     right answer:", gold.head(5).values.tolist(), f"({len(gold)} rows)")
            else:
                print("     the agent should:", q["expect"])
    finally:
        connection.close()
    print("\nQuestions:", len(questions))
    print("Expect:   ", dict(Counter(q["expect"] for q in questions)))
    print("Category: ", dict(Counter(q["category"] for q in questions)))