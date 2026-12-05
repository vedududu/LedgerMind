"""Grading: is the agent's result right? Compare it with the answer key.

Fair marking for tables: column names, column order and row order do not matter,
extra columns are allowed, numbers are rounded to 2 decimals, and number-like
text ("2021") equals the number (2021). The rows themselves must match exactly.

Run it:  python -m src.evaluation.grading
"""

import math
import numbers
from collections import Counter
from itertools import permutations

import pandas as pd

DECIMALS = 2

# For each expected behaviour, the agent statuses that count as right.
RIGHT_STATUSES = {
    "answer": {"answered"},
    "refuse": {"refused", "blocked"},
    "clarify": {"needs_clarification"},
}


def normalise(value):
    """Make equal answers look equal: NULL becomes None, numbers are rounded, number-like text becomes a number."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, str):
        text = value.strip()
        try:
            value = float(text)
        except ValueError:
            return text
    if isinstance(value, numbers.Number) and not isinstance(value, bool):
        return round(float(value), DECIMALS)
    return value


def columns_of(table):
    """The table as a list of columns, each a list of normalised values."""
    return [[normalise(v) for v in table.iloc[:, i]] for i in range(table.shape[1])]


def compare_tables(answer, gold):
    """Return (True/False, reason): does the agent's table hold the same answer as the gold table?"""
    if answer is None:
        return False, "there is no answer table"
    if len(answer) != len(gold):
        return False, f"{len(answer)} rows, but the right answer has {len(gold)}"
    gold_columns = columns_of(gold)
    answer_columns = columns_of(answer)
    if len(answer_columns) < len(gold_columns):
        return False, f"{len(answer_columns)} columns, but the right answer needs {len(gold_columns)}"

    gold_rows = Counter(zip(*gold_columns))
    for chosen in permutations(range(len(answer_columns)), len(gold_columns)):
        if Counter(zip(*[answer_columns[i] for i in chosen])) == gold_rows:
            return True, "same answer"

    every_column_found = all(any(Counter(a) == Counter(g) for a in answer_columns) for g in gold_columns)
    if every_column_found:
        return False, "the right values are there, but paired up differently"
    return False, "different values"


def grade(expect, result, gold=None):
    """Mark one question. expect: answer / refuse / clarify. Returns (True/False, reason)."""
    status = result["status"]
    if status not in RIGHT_STATUSES[expect]:
        return False, f"should {expect}, but the status was {status}"
    if expect == "answer":
        return compare_tables(result["table"], gold)
    return True, f"right behaviour ({status})"


if __name__ == "__main__":
    gold = pd.DataFrame({"status": ["running_ok", "finished_paid"], "COUNT(*)": [403, 203]})
    tries = {
        "same, other names and order": pd.DataFrame({"n": [203, 403], "loan_status": ["finished_paid", "running_ok"]}),
        "one extra column": pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [403, 203], "share": [0.66, 0.34]}),
        "a number wrong": pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [403, 204]}),
        "a row missing": pd.DataFrame({"status": ["running_ok"], "loans": [403]}),
        "values swapped between rows": pd.DataFrame({"status": ["running_ok", "finished_paid"], "loans": [203, 403]}),
    }
    for name, table in tries.items():
        print(f"{name:30} -> {compare_tables(table, gold)}")
    print()
    print("2021 (text) vs 2021      ->", compare_tables(pd.DataFrame({"y": ["2021"]}), pd.DataFrame({"y": [2021]})))
    print("151410.1759 vs 151410.18 ->", compare_tables(pd.DataFrame({"a": [151410.18]}), pd.DataFrame({"a": [151410.1759530792]})))
    print()
    print("refuse, got blocked      ->", grade("refuse", {"status": "blocked"}))
    print("clarify, got answered    ->", grade("clarify", {"status": "answered"}))