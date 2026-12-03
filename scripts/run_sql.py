"""Run one SQL query on the LedgerMind database and print the result as a table.

Usage:  python scripts/run_sql.py "SELECT * FROM clients LIMIT 5"

The database is opened READ-ONLY: a query can look at the data but never change it.
"""

import sqlite3
import sys
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "ledgermind.db"
MAX_ROWS_SHOWN = 50  # never flood the screen with a million rows


def main():
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python scripts/run_sql.py "SELECT ..."')
    query = sys.argv[1]

    connection = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    try:
        result = pd.read_sql_query(query, connection)
    except pd.errors.DatabaseError as error:
        raise SystemExit(f"SQL error: {error}")
    finally:
        connection.close()

    print(result.head(MAX_ROWS_SHOWN).to_string(index=False))
    if len(result) > MAX_ROWS_SHOWN:
        print(f"\n(showing the first {MAX_ROWS_SHOWN} of {len(result):,} rows)")
    else:
        print(f"\n({len(result):,} rows)")


if __name__ == "__main__":
    main()