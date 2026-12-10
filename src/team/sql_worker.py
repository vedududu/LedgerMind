"""The SQL worker: asks Part A's SQL agent, then copies its result onto a standard reply slip.

    question -> ask_database() (Part A, unchanged) -> big result dict -> make_reply() -> reply slip

The table becomes a sentence with a fixed template (no extra AI call), and the worker never crashes:
if the agent fails, the slip says status "error".

Run it:  python -m src.team.sql_worker "How many loans does the bank have in total?"   (uses the AI: 2 Groq calls)
"""

import numbers
import sys

import pandas as pd

from src.sql_agent.agent import ask_database
from src.team.reply import Reply, make_reply, reply_to_text

MAX_LISTED_ROWS = 5  # a longer table is summarised; the full table stays in details["table"]


def format_value(value):
    """One table cell as text: 1234 -> '1,234', 151410.1759 -> '151,410.18', missing -> 'empty'."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return "empty"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, numbers.Integral):
        return f"{value:,}"
    if isinstance(value, numbers.Real):
        return f"{value:,.2f}"
    return str(value)


def table_to_sentence(table):
    """Turn the answer table into a plain sentence with a fixed template."""
    columns = ", ".join(str(column).replace("_", " ") for column in table.columns)
    if table.empty:
        return "No matching records were found."
    if table.shape == (1, 1):
        return f"The answer is {format_value(table.iat[0, 0])} ({columns})."
    rows = [", ".join(format_value(value) for value in row) for row in table.head(MAX_LISTED_ROWS).itertuples(index=False)]
    if len(table) <= MAX_LISTED_ROWS:
        return f"Found {len(table)} rows ({columns}): " + "; ".join(rows) + "."
    return f"Found {len(table)} rows ({columns}). The first {MAX_LISTED_ROWS}: " + "; ".join(rows) + "."


def plain_table(table):
    """The table as plain lists. A slip must hold plain data only: LangGraph cannot save a pandas table with the case."""
    parts = table.to_dict("split")
    return {"columns": parts["columns"], "rows": parts["data"]}


def sql_worker(question, ask=ask_database) -> Reply:
    """Answer from the database and return a reply slip. `ask` can be swapped for a fake in tests."""
    try:
        result = ask(question)
    except Exception as error:  # Groq down, no API key, database missing...: report it, never crash the team
        return make_reply("sql", question, "error", f"The SQL agent failed: {error}")

    status = result["status"]
    if status == "answered":
        return make_reply(
            "sql", question, "answered",
            table_to_sentence(result["table"]),
            confidence=result["confidence"] or "low",
            sources=[f"SQL: {result['ran_sql']}"],
            details={
                "table": plain_table(result["table"]),
                "explanation": result["explanation"],
                "assumptions": result["assumptions"],
                "warnings": result["warnings"],
                "confidence_reasons": result["confidence_reasons"],
            },
        )
    if status == "needs_clarification":
        return make_reply("sql", question, "needs_clarification", result["clarifying_question"])
    if status == "refused":
        reason = result["explanation"] or "the bank's database does not hold this information"
        return make_reply("sql", question, "cannot_answer", f"I cannot answer this from the bank's database: {reason}")
    if status == "blocked":
        return make_reply("sql", question, "cannot_answer",
                          f"This request was blocked by the safety rules (the database is read-only): {result['message']}")
    # timeout or sql_error: something went wrong while running the query
    return make_reply("sql", question, "error", f"The database query did not work ({status}): {result['message']}")


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans does the bank have in total?"
    print(reply_to_text(sql_worker(question)))