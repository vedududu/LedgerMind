"""Try the SQL writer on 10 questions: the AI writes the SQL, we run it (read-only) and look.

This is NOT the real exam (that is Phase A5). It is a first look at what the AI
gets right and wrong, so we know what Phases A3 and A4 have to fix.

Run it:  python -m scripts.try_sql_writer
"""

import time

import pandas as pd

from src.sql_agent.schema_reader import connect_read_only
from src.sql_agent.sql_writer import get_schema_text, write_sql

QUESTIONS = [
    "How many clients does the bank have?",
    "How many cards of each type are there?",
    "Which 5 districts have the most clients?",
    "Show the 5 biggest loans that are running in debt, with the client ID of the account owner.",
    "How much money went out of account 734 in December 2026?",
    "Which merchant category had the most card payments last month?",
    "How many accounts were opened in 2025?",
    "What is the current balance of account 734?",
    "What is the phone number of client 100?",
    "Who are our best customers?",
]


def main():
    print("Building the schema text (only once)...")
    start = time.perf_counter()
    get_schema_text()
    print(f"Done in {time.perf_counter() - start:.1f} seconds\n")

    usage = []
    counts = {"ran": 0, "refused": 0, "sql_error": 0}
    connection = connect_read_only()
    try:
        for number, question in enumerate(QUESTIONS, start=1):
            start = time.perf_counter()
            result = write_sql(question, usage_log=usage)
            seconds = time.perf_counter() - start

            print(f"Q{number}. {question}  ({seconds:.1f} s)")
            print("  SQL:", " ".join(result["sql"].split()) or "(none)")
            print("  Why:", result["explanation"])
            if not result["sql"]:
                counts["refused"] += 1
            else:
                try:
                    table = pd.read_sql_query(result["sql"], connection)
                    counts["ran"] += 1
                    print(table.head(5).to_string(index=False))
                    print(f"  ({len(table)} rows)")
                except Exception as error:
                    counts["sql_error"] += 1
                    print("  SQL ERROR:", error)
            print()
    finally:
        connection.close()

    tokens_in = sum(call["in"] for call in usage)
    tokens_out = sum(call["out"] for call in usage)
    print(f"Ran: {counts['ran']} | Refused: {counts['refused']} | SQL errors: {counts['sql_error']}")
    print(f"Tokens: {tokens_in:,} in + {tokens_out:,} out, for {len(usage)} questions")


if __name__ == "__main__":
    main()