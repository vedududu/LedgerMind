"""Tests for the policy rules. A tiny main database and a tiny action store are built in a temporary folder."""

import hashlib
import sqlite3

import pytest

from src.actions.rules import BLOCK_REASONS, check_block, check_refund, read_only
from src.actions.store import SCHEMA

# card 7 belongs to account 50 (client 500); card 8 is already blocked
# payments: 101 disputed after 10 days (₹4,000) · 102 disputed after exactly 60 days (₹800)
#           103 disputed after 61 days · 104 no dispute · 105 disputed and already refunded
#           900 is a transfer, not a card payment


@pytest.fixture
def dbs(tmp_path):
    main_path, store_path = tmp_path / "main.db", tmp_path / "actions.db"
    main = sqlite3.connect(main_path)
    main.executescript("""
        CREATE TABLE account_users (account_user_id INTEGER PRIMARY KEY, client_id INTEGER, account_id INTEGER, role TEXT);
        CREATE TABLE cards (card_id INTEGER PRIMARY KEY, account_user_id INTEGER, card_type TEXT, issued_date TEXT);
        CREATE TABLE transactions (transaction_id INTEGER PRIMARY KEY, account_id INTEGER, transaction_date TEXT, amount REAL);
        CREATE TABLE card_payments (transaction_id INTEGER PRIMARY KEY, card_id INTEGER, merchant_id INTEGER);
        INSERT INTO account_users VALUES (1, 500, 50, 'owner'), (2, 600, 60, 'owner');
        INSERT INTO cards VALUES (7, 1, 'gold', '2025-01-10'), (8, 2, 'classic', '2024-05-01');
        INSERT INTO transactions VALUES (101, 50, '2026-11-01', 4000.0), (102, 50, '2026-10-01', 800.0),
            (103, 50, '2026-10-01', 500.0), (104, 50, '2026-12-01', 300.0), (105, 50, '2026-12-01', 250.0),
            (900, 50, '2026-12-01', 1000.0);
        INSERT INTO card_payments VALUES (101, 7, 1), (102, 7, 1), (103, 7, 1), (104, 7, 1), (105, 7, 1);
    """)
    main.commit()
    main.close()
    store = sqlite3.connect(store_path)
    store.executescript(SCHEMA)
    store.executescript("""
        INSERT INTO disputes VALUES (1, 101, '2026-11-11', 'the amount is different from the receipt'),
            (2, 102, '2026-11-30', 'the goods never arrived'), (3, 103, '2026-12-01', 'the client did not make the payment'),
            (4, 105, '2026-12-05', 'the client was charged twice for one purchase');
        INSERT INTO card_blocks VALUES (1, 8, 'lost or stolen', 'Asha', '2026-12-20T10:00', 'case-0');
        INSERT INTO refunds VALUES (1, 105, 4, 50, 250.0, 'double charge', 'Ravi', '2026-12-10T09:00', 'case-0');
    """)
    store.commit()
    store.close()
    return {"main_db": main_path, "store_path": store_path}


# ---------------- card blocks ----------------

def test_a_block_with_an_allowed_reason_is_allowed_and_the_facts_come_from_the_database(dbs):
    checked = check_block(7, "lost_or_stolen", "wallet stolen", **dbs)
    assert checked["allowed"] and checked["problems"] == []
    assert checked["facts"] == {"card_type": "gold", "issued_date": "2025-01-10", "account_id": 50, "client_id": 500,
                                "reason": BLOCK_REASONS["lost_or_stolen"]}


@pytest.mark.parametrize("card_id", [0, -3, "7", 7.0, True, None])
def test_a_card_id_must_be_a_real_whole_number(dbs, card_id):
    checked = check_block(card_id, "lost_or_stolen", **dbs)
    assert not checked["allowed"]
    assert "whole number above 0" in checked["problems"][0]


def test_a_card_that_does_not_exist_cannot_be_blocked(dbs):
    assert check_block(99, "lost_or_stolen", **dbs)["problems"] == ["card 99 does not exist"]


@pytest.mark.parametrize("reason_code", ["account_overdrawn", "late_loan_payment", "", None, "Lost_or_stolen"])
def test_only_the_four_policy_reasons_are_accepted(dbs, reason_code):
    checked = check_block(7, reason_code, **dbs)
    assert not checked["allowed"]
    assert "must not be blocked only because the account is overdrawn" in checked["problems"][0]


def test_an_already_blocked_card_with_a_bad_reason_gets_both_problems(dbs):
    problems = check_block(8, "account_overdrawn", **dbs)["problems"]
    assert len(problems) == 2
    assert "already blocked" in problems[0] and "Asha" in problems[0]
    assert "not an allowed reason" in problems[1]


# ---------------- refunds ----------------

def test_a_refund_within_the_rules_is_allowed_and_goes_back_to_the_paying_account(dbs):
    checked = check_refund(101, 4000.0, "receipt shows ₹400", **dbs)
    assert checked["allowed"] and checked["problems"] == []
    assert checked["facts"]["refund_to_account"] == 50
    assert checked["facts"]["days_to_dispute"] == 10
    assert checked["facts"]["dispute_id"] == 1


@pytest.mark.parametrize("transaction_id, amount, allowed", [(102, 800.0, True), (103, 500.0, False)])
def test_the_60_day_window_counts_day_60_in_and_day_61_out(dbs, transaction_id, amount, allowed):
    checked = check_refund(transaction_id, amount, **dbs)
    assert checked["allowed"] is allowed
    if not allowed:
        assert "61 days after the payment; the limit is 60 days" in checked["problems"][0]


def test_a_payment_without_a_dispute_cannot_be_refunded(dbs):
    assert check_refund(104, 300.0, **dbs)["problems"] == ["there is no dispute for this payment; a refund needs a dispute first"]


@pytest.mark.parametrize("transaction_id", [900, 12345])  # a transfer, and a transaction that does not exist
def test_only_card_payments_can_be_refunded(dbs, transaction_id):
    assert "is not a card payment" in check_refund(transaction_id, 10.0, **dbs)["problems"][0]


def test_a_payment_is_refunded_only_once(dbs):
    problems = check_refund(105, 250.0, **dbs)["problems"]
    assert problems == ["this payment was already refunded (₹250.00 on 2026-12-10T09:00, approved by Ravi)"]


@pytest.mark.parametrize("amount, allowed", [(4000.0, True), (4000, True), (4000.01, False), (5000.0, False)])
def test_never_more_than_the_original_payment(dbs, amount, allowed):
    checked = check_refund(101, amount, "receipt shows ₹400", **dbs)
    assert checked["allowed"] is allowed


@pytest.mark.parametrize("amount", [0, -50.0, "100", True, 10.555, float("nan"), float("inf"), None])
def test_the_amount_must_be_a_real_positive_number_with_at_most_2_decimals(dbs, amount):
    checked = check_refund(101, amount, "a reason", **dbs)
    assert not checked["allowed"]
    assert "a number above 0 with at most 2 decimals" in checked["problems"][0]


@pytest.mark.parametrize("amount, reason, allowed", [
    (2500.0, "", False), (2500.0, "   ", False), (2500.0, None, False),
    (2500.0, "receipt shows ₹400", True), (2000.0, "", True), (300.0, "", True),
])
def test_refunds_above_2000_need_a_written_reason(dbs, amount, reason, allowed):
    checked = check_refund(101, amount, reason, **dbs)
    assert checked["allowed"] is allowed
    if not allowed:
        assert checked["problems"] == ["refunds above ₹2,000 need a written reason"]


def test_a_bad_id_is_refused_before_any_lookup(dbs):
    assert "whole number above 0" in check_refund("101", 10.0, **dbs)["problems"][0]


def test_checking_never_changes_either_database(dbs):
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in dbs.values()]
    check_block(7, "lost_or_stolen", **dbs)
    check_refund(101, 4000.0, "receipt shows ₹400", **dbs)
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in dbs.values()] == before


def test_the_main_database_is_opened_read_only(dbs):
    with read_only(dbs["main_db"]) as main:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            main.execute("DELETE FROM cards")