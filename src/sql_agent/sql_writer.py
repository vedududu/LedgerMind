"""SQL writer: turns a bank employee's question into one SQLite query, using the AI.

The AI gets two things: our RULES (with the schema text inside) and the QUESTION.
The rules and schema are the same for every question, so they go first and are
built only once. Only the question at the end changes.

Run it:  python -m src.sql_agent.sql_writer "How many loans are running in debt?"
"""

import json
import sys
import time
from functools import cache

from src.llm import ask_llm
from src.sql_agent.schema_reader import describe_schema

BANK_TODAY = "2027-01-01"  # the bank's "today" (our data ends on 2026-12-31); never use the real clock

RULES = f"""You write SQLite queries for LedgerMind Demo Bank (a pretend bank).

Rules:
1. Write ONE read-only SELECT query that answers the question. Never change data.
2. Use only the tables and columns listed in the database description below.
3. Today is {BANK_TODAY}. Use this date for words like "today", "last month" or "this year".
   Never use date('now').
4. Give calculated columns short, clear names with AS.
5. If the database cannot answer the question, set "sql" to "" and say why in "explanation".
6. If the question has a vague word (like "best", "big", "active" or "recent") and different
   sensible meanings would give clearly different answers, do not guess: set "sql" to "" and
   ask ONE short question in "clarifying_question". If a small guess is safe, write the query
   and list every guess in "assumptions": how you read a date word, which column you chose
   for a word like "biggest", a name you matched, or how many rows you decided to show.

Reply in JSON with exactly four keys:
  "sql": the query, as one string
  "explanation": one or two plain sentences that tell a bank employee what the query does
  "assumptions": a list of short sentences, one for each guess you made ([] if none)
  "clarifying_question": one short question for the employee, or "" if none is needed"""


@cache
def get_schema_text():
    """The schema text. Building it takes about 8 seconds, so do it once and remember it."""
    return describe_schema()


def build_system_prompt():
    """Our rules plus the database description: the fixed part, the same for every question."""
    return RULES + "\n\nDatabase description:\n\n" + get_schema_text()


def read_reply(reply):
    """Turn the AI's JSON text into a dict with 4 keys, or stop with a clear error."""
    try:
        answer = json.loads(reply)
    except json.JSONDecodeError:
        raise ValueError(f"The AI's reply is not JSON: {reply[:200]}")
    if not isinstance(answer, dict) or "sql" not in answer or "explanation" not in answer:
        raise ValueError(f"The AI's reply is missing 'sql' or 'explanation': {reply[:200]}")

    assumptions = answer.get("assumptions") or []
    if isinstance(assumptions, str):
        assumptions = [assumptions]  # one guess sent as plain text instead of a list
    return {
        "sql": (answer["sql"] or "").strip(),
        "explanation": (answer["explanation"] or "").strip(),
        "assumptions": [str(guess).strip() for guess in assumptions if str(guess).strip()],
        "clarifying_question": (answer.get("clarifying_question") or "").strip(),
    }


def write_sql(question, usage_log=None):
    """Ask the AI to turn one question into SQL. Returns the dict from read_reply()."""
    reply = ask_llm(question, system=build_system_prompt(), json_reply=True, usage_log=usage_log)
    return read_reply(reply)


def fix_sql(question, failed_sql, error, usage_log=None):
    """Show the AI its SQL and the database's error message, and ask for a corrected query."""
    prompt = (
        f"Question: {question}\n\n"
        f"Your SQL:\n{failed_sql}\n\n"
        f"The database rejected it with this error:\n{error}\n\n"
        "Write a corrected query that answers the question."
    )
    reply = ask_llm(prompt, system=build_system_prompt(), json_reply=True, usage_log=usage_log)
    return read_reply(reply)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans are running in debt?"
    usage = []
    start = time.perf_counter()
    result = write_sql(question, usage_log=usage)
    print("Question:   ", question)
    print("SQL:        ", result["sql"] or "(none)")
    print("Explanation:", result["explanation"])
    for guess in result["assumptions"]:
        print("Assumption: ", guess)
    if result["clarifying_question"]:
        print("Asks back:  ", result["clarifying_question"])
    print(f"Took {time.perf_counter() - start:.1f} seconds | tokens: {usage}")