"""Fixtures shared by several test files. pytest finds this file by its name and loads it by itself."""

import sqlite3

import pytest


@pytest.fixture
def numbers_db(tmp_path):
    """A tiny database with one table: the numbers 1 to 5."""
    db_path = tmp_path / "numbers.db"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE numbers (n INTEGER)")
    connection.executemany("INSERT INTO numbers VALUES (?)", [(n,) for n in range(1, 6)])
    connection.commit()
    connection.close()
    return db_path