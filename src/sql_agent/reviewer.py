"""Reviewer: a second, separate AI call that checks the SQL really answers the question.

It reads the SQL back into plain words ("back-translation") and compares that with the
question. It gets NO database description, so the call is small and cheap, and it
judges only what the SQL says, not what the writer meant.

Run it:  python -m src.sql_agent.reviewer
"""

import json

from src.llm import ask_llm
from src.sql_agent.sql_writer import BANK_TODAY

REVIEW_RULES = f"""You review SQLite queries written for a bank employee's question.
Today is {BANK_TODAY}.

Facts about this bank's data (do not report a problem that these facts rule out):
- Every client uses exactly one account. Every account has exactly one 'owner' in account_users,
  and may also have one 'authorised_user'. So a JOIN to account_users counts each account once
  only if it keeps role = 'owner' (or picks one client).
- Every account has at most one loan and at most one card.
- Every account has at least one transaction. There is no balance column anywhere else: an account's
  current balance is the balance_after of its latest transaction.
- An account can have several transactions on the same date.

Step 1: Say in one plain sentence what the SQL really returns, reading only the SQL.
Step 2: Compare that with the question. Look for: a wrong filter value or date range,
        a missing or extra condition, the wrong thing counted or summed, a JOIN that can
        count the same thing twice, or an answer to a different question.

Reply in JSON with exactly three keys:
  "sql_does": your plain sentence from step 1
  "matches": true if the SQL answers the question; false if it does not, or if any
             problem you found could make the numbers wrong
  "problems": a list of short sentences, one for each problem you found ([] if none)"""


def read_review(reply):
    """Turn the reviewer's JSON text into {"sql_does", "matches", "problems"}, or stop with a clear error."""
    try:
        answer = json.loads(reply)
    except json.JSONDecodeError:
        raise ValueError(f"The reviewer's reply is not JSON: {reply[:200]}")
    if not isinstance(answer, dict) or not isinstance(answer.get("matches"), bool):
        raise ValueError(f"The reviewer's reply has no true/false 'matches': {reply[:200]}")

    problems = answer.get("problems") or []
    if isinstance(problems, str):
        problems = [problems]
    return {
        "sql_does": (answer.get("sql_does") or "").strip(),
        "matches": answer["matches"],
        "problems": [str(problem).strip() for problem in problems if str(problem).strip()],
    }


def review_sql(question, sql, usage_log=None):
    """Ask a separate AI call whether this SQL answers this question."""
    prompt = f"Question: {question}\n\nSQL:\n{sql}"
    reply = ask_llm(prompt, system=REVIEW_RULES, json_reply=True, usage_log=usage_log)
    return read_review(reply)


if __name__ == "__main__":
    question = "How many loans are running in debt?"
    tries = [
        ("the right SQL", "SELECT COUNT(*) AS loans_in_debt FROM loans WHERE status = 'running_in_debt'"),
        ("a wrong filter", "SELECT COUNT(*) AS loans_in_debt FROM loans WHERE status = 'running_ok'"),
    ]
    usage = []
    for label, sql in tries:
        review = review_sql(question, sql, usage_log=usage)
        print(f"--- {label}: {sql}")
        print("SQL does:", review["sql_does"])
        print("Matches: ", review["matches"])
        for problem in review["problems"]:
            print("Problem: ", problem)
    print("Tokens:", usage)