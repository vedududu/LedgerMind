"""Runner: the ONLY way the AI's SQL reaches the database.

Every query goes through all our safety layers, in this order:
  1. check_sql()   - one read-only SELECT, nothing forbidden inside   (guardrails.py)
  2. add_limit()   - at most MAX_ROWS rows come back                  (guardrails.py)
  3. read-only     - SQLite itself refuses any change                 (connect_read_only)
  4. time limit    - a query that runs too long is stopped            (this file)

Run it:  python -m src.sql_agent.runner
"""

import sqlite3
import time

import pandas as pd

from src.sql_agent.guardrails import UnsafeSQLError, add_limit, check_sql
from src.sql_agent.schema_reader import DB_PATH, connect_read_only

TIMEOUT_SECONDS = 5  # longest any one query may run


class QueryTimeoutError(Exception):
    """Raised when a query runs longer than the time limit and is stopped."""


def run_safely(sql, db_path=DB_PATH, timeout_seconds=TIMEOUT_SECONDS):
    """Check, limit and run the AI's SQL. Returns (the SQL that really ran, the result table)."""
    final_sql = add_limit(check_sql(sql))  # stops here with UnsafeSQLError if the query is not safe

    connection = connect_read_only(db_path)
    deadline = time.perf_counter() + timeout_seconds

    def time_is_up():
        return time.perf_counter() > deadline  # True tells SQLite to stop the query

    connection.set_progress_handler(time_is_up, 10_000)  # SQLite asks every 10,000 small steps
    try:
        cursor = connection.execute(final_sql)
        rows = cursor.fetchall()
        columns = [description[0] for description in cursor.description]
    except sqlite3.OperationalError as error:
        if "interrupted" in str(error):
            raise QueryTimeoutError(f"The query took longer than {timeout_seconds} seconds, so it was stopped.")
        raise  # any other database error (like a wrong column name) goes up unchanged
    finally:
        connection.close()
    return final_sql, pd.DataFrame(rows, columns=columns)


if __name__ == "__main__":
    tries = [
        "SELECT loan_id, amount FROM loans WHERE status = 'running_in_debt' ORDER BY amount DESC LIMIT 3",
        "DELETE FROM loans",
        "SELECT COUNT(*) AS pairs FROM transactions AS t1, transactions AS t2",
        "SELECT loan_amount FROM loans",
    ]
    for sql in tries:
        print("SQL:", sql)
        start = time.perf_counter()
        try:
            final_sql, table = run_safely(sql)
            print("RAN:", final_sql)
            print(table.to_string(index=False))
        except UnsafeSQLError as error:
            print("BLOCKED:", error)
        except QueryTimeoutError as error:
            print("STOPPED:", error)
        except sqlite3.Error as error:
            print("SQL ERROR:", error)
        print(f"({time.perf_counter() - start:.1f} s)\n")