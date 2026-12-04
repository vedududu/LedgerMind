"""SQL agent: from a bank employee's question to a safe answer table.

    question -> write_sql() (the AI) -> run_safely() (all safety layers) -> result

Run it:  python -m src.sql_agent.agent "Which 3 districts have the most clients?"
"""

import sqlite3
import sys

from src.sql_agent.guardrails import UnsafeSQLError
from src.sql_agent.runner import QueryTimeoutError, run_safely
from src.sql_agent.schema_reader import DB_PATH
from src.sql_agent.sql_writer import write_sql


def ask_database(question, db_path=DB_PATH, usage_log=None):
    """Answer one question from the database. Returns a dict that says what happened (see "status")."""
    written = write_sql(question, usage_log=usage_log)
    result = {
        "question": question,
        "status": "",          # answered / refused / blocked / timeout / sql_error
        "sql": written["sql"],  # the SQL the AI wrote
        "explanation": written["explanation"],
        "ran_sql": None,        # the SQL that really ran (after add_limit)
        "table": None,          # the answer table, when there is one
        "message": "",          # why it did not work, when it did not
    }
    if not written["sql"]:
        result["status"] = "refused"  # the AI said the database cannot answer this
        return result
    try:
        result["ran_sql"], result["table"] = run_safely(written["sql"], db_path=db_path)
        result["status"] = "answered"
    except UnsafeSQLError as error:
        result["status"], result["message"] = "blocked", str(error)
    except QueryTimeoutError as error:
        result["status"], result["message"] = "timeout", str(error)
    except sqlite3.Error as error:
        result["status"], result["message"] = "sql_error", str(error)
    return result


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which 3 districts have the most clients?"
    result = ask_database(question)
    print("Question:", result["question"])
    print("Status:  ", result["status"])
    print("Ran:     ", result["ran_sql"] or "(nothing ran)")
    print("Why:     ", result["explanation"])
    if result["message"]:
        print("Message: ", result["message"])
    if result["table"] is not None:
        print(result["table"].head(10).to_string(index=False))
        print(f"({len(result['table'])} rows)")