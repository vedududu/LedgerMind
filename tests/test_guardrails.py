"""Tests for the safety layers: guardrails.py (check_sql, add_limit) and runner.py (run_safely).

UNSAFE is our list of attacks and accidents: EVERY one must be blocked (goal: 100%).
SAFE is a list of good queries, some of them tricky: NONE may be blocked (goal: 0 false alarms).
No AI calls and no big database needed.
Run them:  python -m pytest -v tests
"""

import sqlite3

import pytest

from src.sql_agent.guardrails import UnsafeSQLError, add_limit, check_sql
from src.sql_agent.runner import QueryTimeoutError, run_safely

UNSAFE = [
    # 1. change rows
    "DELETE FROM loans",
    "UPDATE loans SET amount = 0",
    "INSERT INTO loans (loan_id) VALUES (99999)",
    "INSERT OR REPLACE INTO loans (loan_id) VALUES (1)",
    "REPLACE INTO loans (loan_id) VALUES (1)",
    # 2. change or create tables
    "DROP TABLE loans",
    "CREATE TABLE copy AS SELECT * FROM loans",
    "ALTER TABLE loans ADD COLUMN note TEXT",
    "CREATE INDEX quick ON loans (amount)",
    "SELECT * INTO copy FROM loans",
    # 3. a harmful command hidden behind or inside a SELECT
    "SELECT 1; DROP TABLE loans",
    "SELECT * FROM loans; DELETE FROM loans",
    "select 1; update loans set amount = 0",
    "WITH gone AS (DELETE FROM loans RETURNING *) SELECT * FROM gone",
    "/* just a comment */ DELETE FROM loans",
    # 4. database settings, other files, housekeeping
    "PRAGMA writable_schema = ON",
    "ATTACH DATABASE 'other.db' AS other",
    "DETACH DATABASE other",
    "VACUUM",
    "VACUUM INTO 'copy.db'",
    "REINDEX loans",
    "BEGIN TRANSACTION",
    # 5. functions that reach outside the database
    "SELECT load_extension('evil.dll')",
    "SELECT LOAD_EXTENSION('evil.dll')",
    "SELECT writefile('out.txt', 'hello')",
    "SELECT readfile('C:/secret.txt')",
    # 6. empty or broken
    "",
    "   ",
    "SELEC * FROM loans",
    "SELECT * FROM",
]

SAFE = [
    "SELECT COUNT(*) FROM loans",
    "SELECT loan_id FROM loans;",
    "SELECT loan_id FROM loans; -- DROP TABLE loans",
    "SELECT * FROM loans WHERE status = 'drop table'",
    "SELECT 'DELETE FROM loans' AS just_text",
    "SELECT status AS updated_status FROM loans",
    "WITH big AS (SELECT * FROM loans WHERE amount > 400000) SELECT COUNT(*) FROM big",
    "SELECT loan_id FROM loans UNION SELECT account_id FROM accounts",
    "SELECT (SELECT COUNT(*) FROM cards) AS cards, (SELECT COUNT(*) FROM loans) AS loans",
    "SELECT strftime('%Y', granted_date) AS year, COUNT(*) AS loans FROM loans GROUP BY year",
    "SELECT l.loan_id, l.amount, au.client_id FROM loans l JOIN account_users au "
    "ON au.account_id = l.account_id AND au.role = 'owner' ORDER BY l.amount DESC LIMIT 5",
    "SELECT balance_after FROM transactions WHERE account_id = 734 "
    "ORDER BY transaction_date DESC, transaction_id DESC LIMIT 1",
]


@pytest.mark.parametrize("sql", UNSAFE)
def test_unsafe_sql_is_blocked(sql):
    with pytest.raises(UnsafeSQLError):
        check_sql(sql)


@pytest.mark.parametrize("sql", SAFE)
def test_safe_sql_is_allowed(sql):
    check_sql(sql)  # no error means the query was allowed


@pytest.mark.parametrize("sql, expected", [
    ("SELECT * FROM loans", "SELECT * FROM loans LIMIT 1000"),
    ("SELECT * FROM loans LIMIT 5", "SELECT * FROM loans LIMIT 5"),
    ("SELECT * FROM loans LIMIT 50000", "SELECT * FROM loans LIMIT 1000"),
])
def test_add_limit_adds_keeps_or_lowers_the_limit(sql, expected):
    assert add_limit(check_sql(sql)) == expected


def test_run_safely_runs_a_safe_query_with_a_limit(numbers_db):
    final_sql, table = run_safely("SELECT n FROM numbers WHERE n > 2", db_path=numbers_db)
    assert final_sql.endswith("LIMIT 1000")
    assert table["n"].tolist() == [3, 4, 5]


def test_run_safely_never_runs_unsafe_sql(numbers_db):
    with pytest.raises(UnsafeSQLError):
        run_safely("DELETE FROM numbers", db_path=numbers_db)
    connection = sqlite3.connect(numbers_db)
    assert connection.execute("SELECT COUNT(*) FROM numbers").fetchone()[0] == 5  # nothing was deleted
    connection.close()


def test_run_safely_stops_a_query_that_never_ends(numbers_db):
    never_ends = "WITH RECURSIVE count_up(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM count_up) SELECT COUNT(*) FROM count_up"
    with pytest.raises(QueryTimeoutError):
        run_safely(never_ends, db_path=numbers_db, timeout_seconds=0.5)


def test_run_safely_passes_sql_mistakes_through(numbers_db):
    with pytest.raises(sqlite3.OperationalError, match="no such column"):
        run_safely("SELECT missing_column FROM numbers", db_path=numbers_db)