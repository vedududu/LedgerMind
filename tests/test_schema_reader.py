"""Tests for the schema reader.

They build a TINY database (our real table structure, only 2 loans) in a temporary
folder, so they run in about a second and do not need the big 108 MB database.
Run them:  python -m pytest -v tests
"""

import sqlite3
from pathlib import Path

import pytest

from src.sql_agent.schema_reader import (
    HEADER,
    connect_read_only,
    describe_schema,
    list_tables,
    read_columns,
    read_links,
    value_hint,
)

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "scripts" / "schema.sql"


@pytest.fixture
def tiny_db(tmp_path):
    """A tiny database with our real tables (from schema.sql) and just 2 loans in it."""
    db_path = tmp_path / "tiny.db"
    connection = sqlite3.connect(db_path)
    connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    connection.executemany(
        "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 10, "2026-01-05", 50000, 12, 4166.0, "running_ok"),
            (2, 11, "2026-03-10", 90000, 24, 3750.0, "running_in_debt"),
        ],
    )
    connection.commit()
    connection.close()
    return db_path


@pytest.fixture
def connection(tiny_db):
    """A read-only connection to the tiny database, closed again after each test."""
    connection = connect_read_only(tiny_db)
    yield connection
    connection.close()


def test_list_tables_finds_all_ten_tables_a_to_z(connection):
    assert list_tables(connection) == [
        "account_users", "accounts", "card_payments", "cards", "clients",
        "districts", "loans", "merchants", "standing_orders", "transactions",
    ]


def test_read_links_finds_the_arrows_between_tables(connection):
    assert read_links(connection, "card_payments") == {
        "transaction_id": "transactions.transaction_id",
        "card_id": "cards.card_id",
        "merchant_id": "merchants.merchant_id",
    }


def test_read_columns_marks_the_id_and_the_empty_columns(connection):
    columns = {column["name"]: column for column in read_columns(connection, "transactions")}
    assert columns["transaction_id"]["primary_key"] is True
    assert columns["transaction_id"]["can_be_null"] is False
    assert columns["amount"]["can_be_null"] is False
    assert columns["category"]["can_be_null"] is True


def test_value_hint_picks_the_right_kind_of_hint():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE shops (name TEXT, size TEXT, sales INTEGER, opened_date TEXT)")
    connection.executemany(
        "INSERT INTO shops VALUES (?, ?, ?, ?)",
        [(f"shop {n}", "small" if n < 10 else "big", n * 100, f"2026-01-{n:02d}") for n in range(1, 21)],
    )
    # few different values -> list them all, text in quotes
    assert value_hint(connection, "shops", "size", "TEXT") == "values: 'big', 'small'"
    # many different numbers -> lowest to highest
    assert value_hint(connection, "shops", "sales", "INTEGER") == "from 100 to 2000"
    # many different dates -> first to last date
    assert value_hint(connection, "shops", "opened_date", "TEXT") == "from '2026-01-01' to '2026-01-20'"
    # many different words -> just a few examples
    assert value_hint(connection, "shops", "name", "TEXT").startswith("for example 'shop")
    connection.close()


def test_value_hint_handles_an_empty_column():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE disputes (reason TEXT)")
    assert value_hint(connection, "disputes", "reason", "TEXT") == "no values yet"
    connection.close()


def test_database_cannot_be_changed(connection):
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        connection.execute("DELETE FROM loans")


def test_missing_database_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="Build it first"):
        connect_read_only(tmp_path / "missing.db")


def test_describe_schema_has_header_notes_links_and_values(tiny_db):
    text = describe_schema(tiny_db)
    assert text.startswith(HEADER)
    assert "TABLE loans (2 rows)" in text
    assert "account_id INTEGER, links to accounts.account_id" in text
    assert "status TEXT, values: 'running_in_debt', 'running_ok'" in text
    assert "add role = 'owner'" in text