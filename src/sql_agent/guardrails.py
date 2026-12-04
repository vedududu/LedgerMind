"""Guardrails: check the AI's SQL BEFORE it runs, so only one safe, read-only query reaches the database.

This is layer 2 of our defence. Layer 3 (the read-only connection) still stays underneath it.

Run it:  python -m src.sql_agent.guardrails
"""

import logging

import sqlglot
from sqlglot import exp

logging.getLogger("sqlglot").setLevel(logging.ERROR)  # hide sqlglot's warnings about odd SQL; we block it anyway

# The only kinds of query allowed at the top: a SELECT, or SELECTs glued with UNION / INTERSECT / EXCEPT.
ALLOWED_QUERIES = (exp.Select, exp.SetOperation)

# Parts that change data or the database itself. Not allowed anywhere, not even hidden inside a SELECT.
FORBIDDEN_PARTS = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge,      # change rows
    exp.Create, exp.Drop, exp.Alter,                    # change tables
    exp.Into,                                           # SELECT ... INTO a new table
    exp.Pragma, exp.Attach, exp.Detach,                 # change database settings or open other files
    exp.Command,                                        # anything sqlglot does not know (VACUUM, REINDEX ...)
)

# SQLite functions that can reach outside the database (load code, read or write files).
FORBIDDEN_FUNCTIONS = {"load_extension", "readfile", "writefile"}
MAX_ROWS = 1000  # no answer ever brings back more rows than this

class UnsafeSQLError(Exception):
    """Raised when a query must not run. The message says why, in plain words."""


def check_sql(sql):
    """Stop the query unless it is exactly ONE read-only SELECT. Returns the query as sqlglot read it."""
    if not sql or not sql.strip():
        raise UnsafeSQLError("There is no query to run.")
    try:
        statements = sqlglot.parse(sql, dialect="sqlite")
    except sqlglot.errors.ParseError:
        raise UnsafeSQLError("The query is not valid SQL, so it cannot be checked.")

    # An extra ';' at the end (or a comment after it) shows up as an empty statement: skip those.
    statements = [s for s in statements if s is not None and not isinstance(s, exp.Semicolon)]
    if len(statements) != 1:
        raise UnsafeSQLError(f"Only one query is allowed, but this has {len(statements)}.")

    query = statements[0]
    if not isinstance(query, ALLOWED_QUERIES):
        raise UnsafeSQLError(f"Only SELECT queries are allowed, not {query.key.upper()}.")

    for part in query.walk():
        if isinstance(part, FORBIDDEN_PARTS):
            raise UnsafeSQLError(f"The query contains a forbidden part: {part.key.upper()}.")
        if isinstance(part, exp.Anonymous) and part.name.lower() in FORBIDDEN_FUNCTIONS:
            raise UnsafeSQLError(f"The function {part.name}() is not allowed.")
    return query


def add_limit(query, max_rows=MAX_ROWS):
    """Make sure the query brings back at most max_rows rows. Returns the SQL text, ready to run.

    query is what check_sql() returned. A smaller LIMIT the AI wrote (like LIMIT 5) is kept.
    """
    limit = query.args.get("limit")
    if limit is not None:
        number = limit.expression
        if number.is_int and number.to_py() <= max_rows:
            return query.sql(dialect="sqlite")  # the AI's own LIMIT is small enough: keep it
    return query.limit(max_rows).sql(dialect="sqlite")


if __name__ == "__main__":
    examples = [
        "SELECT COUNT(*) FROM loans WHERE status = 'running_in_debt';",
        "SELECT * FROM loans WHERE status = 'drop table'",
        "SELECT 1; DROP TABLE loans",
        "DELETE FROM loans",
        "WITH gone AS (DELETE FROM loans RETURNING *) SELECT * FROM gone",
        "PRAGMA table_info(loans)",
        "SELECT load_extension('evil.dll')",
        "SELEC * FROM loans",
    ]
    for sql in examples:
        try:
            check_sql(sql)
            print("OK       ", sql)
        except UnsafeSQLError as error:
            print("BLOCKED  ", sql, "\n          ->", error)

    print()
    for sql in [
        "SELECT * FROM transactions",
        "SELECT * FROM loans ORDER BY amount DESC LIMIT 5",
        "SELECT * FROM transactions LIMIT 50000",
        "SELECT COUNT(*) AS total FROM transactions",
    ]:
        print(sql, "\n   ->", add_limit(check_sql(sql)))