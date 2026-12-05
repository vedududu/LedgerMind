"""Schema reader: describes the LedgerMind database in plain text for the AI.

The AI that writes SQL cannot see our database. Before every question we give it
this description: each table, its columns, its links to other tables and hints
about the values inside. Without it, the AI would have to guess names like
"account_users" or "running_in_debt", and guesses make wrong SQL.

Run it:  python -m src.sql_agent.schema_reader
"""

import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "ledgermind.db"

HEADER = (
    "SQLite database of LedgerMind Demo Bank (a pretend bank).\n"
    "Dates are TEXT in 'YYYY-MM-DD' format. Money is in rupees."
)

MAX_VALUES_LISTED = 12  # a column with this many different values or fewer gets all of them listed

# Notes written by us, for facts the database itself cannot tell the AI.
TABLE_NOTES = {
    "account_users": "Who can use each account. Every account has exactly one 'owner' and may also have "
                     "one 'authorised_user'. When joining accounts to clients, add role = 'owner' "
                     "so each account is counted once.",
    "cards": "Only owners have cards. At most one card per account.",
        "transactions": "Every money movement on an account. amount is never negative: "
                    "direction says if money came in (credit) or went out (debit). "
                    "Every account has at least one transaction. "
                    "balance_after is the account's balance just after that transaction. "
                    "An account's CURRENT balance is the balance_after of its latest transaction. "
                    "One account can have several transactions on the same date, so pick exactly one row "
                    "per account with ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY transaction_date DESC, "
                    "transaction_id DESC) = 1. Never join back on the latest date: that counts some accounts twice.",
    "loans": "At most one loan per account.",
    "standing_orders": "Repeating payments an account has set up, such as monthly bills.",
    "merchants": "MADE-UP shops added for the demo (not in the original bank data).",
    "card_payments": "MADE-UP for the demo: links each card_payment transaction to its card and a random shop.",
}


def connect_read_only(db_path=DB_PATH):
    """Open the database so it can be read but never changed."""
    if not db_path.exists():
        raise FileNotFoundError(f"No database at {db_path}. Build it first: python scripts/build_db.py")
    return sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)


def list_tables(connection):
    """Names of all our tables, A to Z (SQLite's own internal tables are skipped)."""
    rows = connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def read_columns(connection, table):
    """Each column of a table: its name, its type, and whether it is the ID or may be empty."""
    columns = []
    for _, name, column_type, not_null, _, primary_key in connection.execute(f'PRAGMA table_info("{table}")'):
        columns.append({
            "name": name,
            "type": column_type,
            "primary_key": primary_key > 0,
            "can_be_null": not not_null and not primary_key,
        })
    return columns


def read_links(connection, table):
    """Links (the arrows on the table map) from this table: {column: 'other_table.column'}."""
    links = {}
    for row in connection.execute(f'PRAGMA foreign_key_list("{table}")'):
        other_table, from_column, to_column = row[2], row[3], row[4]
        links[from_column] = f"{other_table}.{to_column}"
    return links


def count_rows(connection, table):
    """How many rows a table has."""
    return connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]


def value_hint(connection, table, column, column_type):
    """A short hint about what is inside a column, so the AI does not guess values."""
    different = connection.execute(f'SELECT COUNT(DISTINCT "{column}") FROM "{table}"').fetchone()[0]
    if different == 0:
        return "no values yet"
    if different <= MAX_VALUES_LISTED:
        rows = connection.execute(
            f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL ORDER BY 1'
        ).fetchall()
        return "values: " + ", ".join(repr(row[0]) for row in rows)
    if column_type in ("INTEGER", "REAL") or column.endswith("_date"):
        lowest, highest = connection.execute(f'SELECT MIN("{column}"), MAX("{column}") FROM "{table}"').fetchone()
        return f"from {lowest!r} to {highest!r}"
    rows = connection.execute(
        f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL LIMIT 3'
    ).fetchall()
    return "for example " + ", ".join(repr(row[0]) for row in rows)


def describe_table(connection, table):
    """One table as text: a title line, an optional note, then one line per column."""
    lines = [f"TABLE {table} ({count_rows(connection, table):,} rows)"]
    if table in TABLE_NOTES:
        lines.append(f"  Note: {TABLE_NOTES[table]}")
    links = read_links(connection, table)
    for column in read_columns(connection, table):
        parts = [f"{column['name']} {column['type']}"]
        if column["primary_key"]:
            parts.append("ID of this table")
        if column["name"] in links:
            parts.append(f"links to {links[column['name']]}")
        if not column["primary_key"] and column["name"] not in links:
            parts.append(value_hint(connection, table, column["name"], column["type"]))
        if column["can_be_null"]:
            parts.append("can be NULL")
        lines.append("  - " + ", ".join(parts))
    return "\n".join(lines)


def describe_schema(db_path=DB_PATH):
    """The whole database as text, ready to put into the AI's instructions."""
    connection = connect_read_only(db_path)
    try:
        parts = [HEADER]
        for table in list_tables(connection):
            parts.append(describe_table(connection, table))
    finally:
        connection.close()
    return "\n\n".join(parts)


if __name__ == "__main__":
    print(describe_schema())