"""SQL agent: from a bank employee's question to a safe answer table.

    question -> write_sql() (the AI) -> too vague? ask back -> run it safely
             -> SQL error? let the AI fix it (max 2 times)
             -> answered? checks + a second AI call reviews the SQL -> confidence -> result

Run it:  python -m src.sql_agent.agent "Which 3 districts have the most clients?"
"""

import sqlite3
import sys

from src.sql_agent.checks import check_result, rate_confidence
from src.sql_agent.guardrails import UnsafeSQLError
from src.sql_agent.reviewer import review_sql
from src.sql_agent.runner import QueryTimeoutError, run_safely
from src.sql_agent.schema_reader import DB_PATH
from src.sql_agent.sql_writer import fix_sql, write_sql

MAX_FIXES = 2  # how many times the AI may correct its own SQL after a database error


def run_and_report(sql, db_path):
    """Run the SQL safely. Instead of raising errors, return (status, ran_sql, table, message)."""
    try:
        ran_sql, table = run_safely(sql, db_path=db_path)
        return "answered", ran_sql, table, ""
    except UnsafeSQLError as error:
        return "blocked", None, None, str(error)
    except QueryTimeoutError as error:
        return "timeout", None, None, str(error)
    except sqlite3.Error as error:
        return "sql_error", None, None, str(error)


def ask_database(question, db_path=DB_PATH, usage_log=None):
    """Answer one question from the database. Returns a dict that says what happened (see "status")."""
    written = write_sql(question, usage_log=usage_log)
    result = {
        "question": question,
        "status": "",          # answered / needs_clarification / refused / blocked / timeout / sql_error
        "sql": written["sql"],  # the SQL the AI wrote (the last version, after any fixes)
        "explanation": written["explanation"],
        "assumptions": written["assumptions"],                  # guesses the AI says it made
        "clarifying_question": written["clarifying_question"],  # what to ask the employee, if too vague
        "ran_sql": None,        # the SQL that really ran (after add_limit)
        "table": None,          # the answer table, when there is one
        "message": "",          # why it did not work, when it did not
        "warnings": [],         # anything suspicious about the answer (from checks.py)
        "review": None,         # the reviewer's verdict: does the SQL answer the question?
        "confidence": None,     # high / medium / low, for answered questions
        "confidence_reasons": [],  # why the confidence is not high
        "errors_fixed": [],     # database errors the AI was shown so it could fix its SQL
    }
    if written["clarifying_question"]:
        result["status"] = "needs_clarification"  # too vague: ask first, run nothing
        return result
    if not written["sql"]:
        result["status"] = "refused"  # the AI said the database cannot answer this
        return result

    status, ran_sql, table, message = run_and_report(written["sql"], db_path)
    while status == "sql_error" and len(result["errors_fixed"]) < MAX_FIXES:
        result["errors_fixed"].append(message)
        fixed = fix_sql(question, written["sql"], message, usage_log=usage_log)
        if not fixed["sql"]:
            break  # the AI could not fix it: keep the last error
        written = fixed
        status, ran_sql, table, message = run_and_report(written["sql"], db_path)

    result["sql"], result["explanation"], result["assumptions"] = written["sql"], written["explanation"], written["assumptions"]
    result["status"], result["ran_sql"], result["table"], result["message"] = status, ran_sql, table, message
    if status == "answered":
        result["warnings"] = check_result(table)
        result["review"] = review_sql(question, written["sql"], usage_log=usage_log)
        result["confidence"], result["confidence_reasons"] = rate_confidence(result)
    return result


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which 3 districts have the most clients?"
    result = ask_database(question)
    print("Question:  ", result["question"])
    print("Status:    ", result["status"])
    if result["clarifying_question"]:
        print("Asks back: ", result["clarifying_question"])
    for number, error in enumerate(result["errors_fixed"], start=1):
        print(f"Fix {number}:     the AI was shown the error: {error}")
    print("Ran:       ", result["ran_sql"] or "(nothing ran)")
    print("Why:       ", result["explanation"])
    if result["message"]:
        print("Message:   ", result["message"])
    if result["review"]:
        print("Reviewer:  ", result["review"]["sql_does"])
    if result["confidence"]:
        print("Confidence:", result["confidence"].upper())
        for reason in result["confidence_reasons"]:
            print("   -", reason)
    if result["table"] is not None:
        print(result["table"].head(10).to_string(index=False))
        print(f"({len(result['table'])} rows)")