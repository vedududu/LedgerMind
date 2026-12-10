"""Tests for the action store. A tiny main database is built in a temporary folder: no real data needed."""

import hashlib
import sqlite3
from datetime import date, timedelta

import pytest

from src.actions.store import DISPUTE_WINDOW_DAYS, create_store, make_disputes, open_store
from src.sql_agent.sql_writer import BANK_TODAY


@pytest.fixture
def main_db(tmp_path):
    """A tiny main database: 60 card payments, one every 2 days, ending on the bank's today."""
    path = tmp_path / "main.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE transactions (transaction_id INTEGER PRIMARY KEY, transaction_date TEXT, amount REAL)")
    db.execute("CREATE TABLE card_payments (transaction_id INTEGER PRIMARY KEY, card_id INTEGER)")
    today = date.fromisoformat(BANK_TODAY)
    for number in range(60):
        paid = (today - timedelta(days=2 * number)).isoformat()
        db.execute("INSERT INTO transactions VALUES (?, ?, ?)", (100 + number, paid, 500.0 + number))
        db.execute("INSERT INTO card_payments VALUES (?, ?)", (100 + number, 7))
    db.execute("INSERT INTO transactions VALUES (999, ?, 50.0)", (today.isoformat(),))  # not a card payment
    db.commit()
    db.close()
    return path


def payment_dates(main_db):
    db = sqlite3.connect(main_db)
    return dict(db.execute("SELECT transaction_id, transaction_date FROM transactions"))


def test_the_store_has_the_four_tables_and_the_disputes(tmp_path, main_db):
    store = create_store(tmp_path / "actions.db", main_db)
    tables = [name for (name,) in store.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    assert tables == ["approval_log", "card_blocks", "disputes", "refunds"]
    assert store.execute("SELECT COUNT(*) FROM disputes").fetchone()[0] == 24
    for table in ("card_blocks", "refunds", "approval_log"):  # nothing is done before anyone approves
        assert store.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_disputes_are_card_payments_raised_on_or_before_today_and_four_are_late(main_db):
    paid_on = payment_dates(main_db)
    for seed in range(50):  # 50 different random draws, so rare edge cases (exactly day 60) show up
        disputes = make_disputes(main_db, count=24, late=4, seed=seed)
        assert len({transaction_id for transaction_id, _, _ in disputes}) == 24  # no payment disputed twice
        days_after = []
        for transaction_id, raised, reason in disputes:
            assert transaction_id != 999  # never a transaction that is not a card payment
            assert date.fromisoformat(paid_on[transaction_id]) < date.fromisoformat(raised) <= date.fromisoformat(BANK_TODAY)
            assert reason
            days_after.append((date.fromisoformat(raised) - date.fromisoformat(paid_on[transaction_id])).days)
        assert sum(days > DISPUTE_WINDOW_DAYS for days in days_after) == 4, f"seed {seed}"


def test_the_made_up_disputes_are_the_same_on_every_build(main_db):
    assert make_disputes(main_db) == make_disputes(main_db)
    assert make_disputes(main_db) != make_disputes(main_db, seed=7)


def test_building_never_changes_the_main_database(tmp_path, main_db):
    before = hashlib.sha256(main_db.read_bytes()).hexdigest()
    create_store(tmp_path / "actions.db", main_db)
    assert hashlib.sha256(main_db.read_bytes()).hexdigest() == before


def test_an_existing_store_is_never_wiped_without_reset(tmp_path, main_db):
    path = tmp_path / "actions.db"
    store = create_store(path, main_db)
    store.execute("INSERT INTO approval_log VALUES (1, 'case-1', 'block_card', '{}', 'rejected', 'Asha', 'not needed', 'now')")
    store.commit()
    store.close()
    with pytest.raises(FileExistsError, match="--reset"):
        create_store(path, main_db)
    store = open_store(path)
    assert store.execute("SELECT COUNT(*) FROM approval_log").fetchone()[0] == 1  # history kept
    store.close()  # Windows cannot delete a file that is still open
    assert create_store(path, main_db, reset=True).execute("SELECT COUNT(*) FROM approval_log").fetchone()[0] == 0


def test_opening_a_missing_store_fails_and_creates_nothing(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError, match="python -m src.actions.store"):
        open_store(path)
    assert not path.exists()


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO card_blocks (card_id, reason, approved_by, blocked_at, case_id) VALUES (7, 'stolen', 'Asha', 'now', 'c2')",
        "INSERT INTO refunds (transaction_id, dispute_id, account_id, amount, reason, approved_by, refunded_at, case_id) "
        "VALUES (100, 1, 5, 10.0, 'double charge', 'Asha', 'now', 'c2')",
        "INSERT INTO refunds (transaction_id, dispute_id, account_id, amount, reason, approved_by, refunded_at, case_id) "
        "VALUES (101, 1, 5, 0, 'zero', 'Asha', 'now', 'c3')",
        "INSERT INTO refunds (transaction_id, dispute_id, account_id, amount, reason, approved_by, refunded_at, case_id) "
        "VALUES (102, 9999, 5, 10.0, 'no such dispute', 'Asha', 'now', 'c4')",
        "INSERT INTO approval_log (case_id, action, details, decision, staff_name, staff_reason, decided_at) "
        "VALUES ('c5', 'block_card', '{}', 'yes', 'Asha', 'ok', 'now')",
        "INSERT INTO approval_log (case_id, action, details, decision, staff_name, staff_reason, decided_at) "
        "VALUES ('c6', 'delete_account', '{}', 'approved', 'Asha', 'ok', 'now')",
    ],
    ids=["card blocked twice", "payment refunded twice", "zero refund", "refund without a dispute",
         "decision not approved/rejected", "unknown action"],
)
def test_the_store_itself_refuses_rule_breaking_rows(tmp_path, main_db, sql):
    create_store(tmp_path / "actions.db", main_db).close()
    store = open_store(tmp_path / "actions.db")  # open_store switches on the foreign-key check
    store.execute("INSERT INTO card_blocks (card_id, reason, approved_by, blocked_at, case_id) VALUES (7, 'stolen', 'Asha', 'now', 'c1')")
    store.execute("INSERT INTO refunds (transaction_id, dispute_id, account_id, amount, reason, approved_by, refunded_at, case_id) "
                  "VALUES (100, 1, 5, 10.0, 'double charge', 'Asha', 'now', 'c1')")
    with pytest.raises(sqlite3.IntegrityError):
        store.execute(sql)