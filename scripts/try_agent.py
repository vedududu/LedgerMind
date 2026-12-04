"""Re-run the 10 trial questions from Phase A2, this time through the WHOLE agent.

Phase A2 only asked: did the AI's SQL run? This asks what the agent does now:
does it ask back, refuse, fix its own mistakes, and how confident is it?

Run it:  python -m scripts.try_agent
"""

import time
from collections import Counter

from scripts.try_sql_writer import QUESTIONS
from src.sql_agent.agent import ask_database
from src.sql_agent.sql_writer import get_schema_text


def main():
    print("Building the schema text (only once)...")
    get_schema_text()

    usage = []
    statuses = Counter()
    confidences = Counter()
    start_all = time.perf_counter()
    for number, question in enumerate(QUESTIONS, start=1):
        start = time.perf_counter()
        result = ask_database(question, usage_log=usage)
        seconds = time.perf_counter() - start
        statuses[result["status"]] += 1
        if result["confidence"]:
            confidences[result["confidence"]] += 1

        print(f"\nQ{number}. {question}  ({seconds:.1f} s)")
        print("  Status:    ", result["status"], f"(after {len(result['errors_fixed'])} fix(es))" if result["errors_fixed"] else "")
        if result["clarifying_question"]:
            print("  Asks back: ", result["clarifying_question"])
        if result["sql"]:
            print("  SQL:       ", " ".join(result["sql"].split()))
        if result["status"] != "answered":
            print("  Why:       ", result["message"] or result["explanation"])
        if result["confidence"]:
            print("  Confidence:", result["confidence"].upper())
            for reason in result["confidence_reasons"]:
                print("     -", reason)
        if result["table"] is not None:
            print(result["table"].head(5).to_string(index=False))
            print(f"  ({len(result['table'])} rows)")

    tokens_in = sum(call["in"] for call in usage)
    tokens_out = sum(call["out"] for call in usage)
    print("\nStatuses:   ", dict(statuses))
    print("Confidence: ", dict(confidences))
    print(f"AI calls: {len(usage)} | Tokens: {tokens_in:,} in + {tokens_out:,} out | "
          f"Total time: {time.perf_counter() - start_all:.0f} s")


if __name__ == "__main__":
    main()