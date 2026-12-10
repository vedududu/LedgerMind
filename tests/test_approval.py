"""Tests for the approval step. Tiny databases in a temporary folder: no AI, and the real ones are never touched."""

import json
import sqlite3
from contextlib import closing

import pytest

import src.actions.approval as approval
from src.actions.approval import carry_out, read_decision
from src.actions.store import SCHEMA

BLOCK = {"action": "block_card", "arguments": {"card_id": 7, "reason_code": "lost_or_stolen", "note": None}}
REFUND = {"action": "refund_disputed_charge", "arguments": {"transaction_id": 101, "amount": 800.0, "reason": ""}}
YES = {"decision": "approved", "staff_name": "Priya", "staff_reason": "client phoned"}
NO = {"decision": "rejected", "staff_name": "Ravi", "staff_reason": "no proof yet"}


@pytest.fixture
def dbs(tmp_path):
    """Card 7 and card payment 101 (₹800) belong to account 50; payment 101 is dispute 1."""
    main_path, store_path = tmp_path / "main.db", tmp_path / "actions.db"
    with closing(sqlite3.connect(main_path)) as main:
        main.executescript("""
            CREATE TABLE account_users (account_user_id INTEGER, client_id INTEGER, account_id INTEGER);
            CREATE TABLE cards (card_id INTEGER, account_user_id INTEGER, card_type TEXT, issued_date TEXT);
            CREATE TABLE transactions (transaction_id INTEGER, account_id INTEGER, transaction_date TEXT, amount REAL);
            CREATE TABLE card_payments (transaction_id INTEGER, card_id INTEGER);
            INSERT INTO account_users VALUES (1, 500, 50);
            INSERT INTO cards VALUES (7, 1, 'gold', '2025-01-10');
            INSERT INTO transactions VALUES (101, 50, '2026-11-01', 800.0);
            INSERT INTO card_payments VALUES (101, 7);
        """)
    with closing(sqlite3.connect(store_path)) as store:
        store.executescript(SCHEMA + "INSERT INTO disputes VALUES (1, 101, '2026-11-11', 'the goods never arrived');")
    return {"main_db": main_path, "store_path": store_path}


def rows(dbs, query):
    with closing(sqlite3.connect(dbs["store_path"])) as store:
        return store.execute(query).fetchall()


def counts(dbs):
    """How many rows: (card blocks, refunds, log lines)."""
    return tuple(rows(dbs, f"SELECT COUNT(*) FROM {table}")[0][0] for table in ("card_blocks", "refunds", "approval_log"))


# ---------------- reading the person's answer ----------------

@pytest.mark.parametrize("word, meaning", [("approve", "approved"), (" approve ", "approved"), ("reject", "rejected")])
def test_a_clear_answer_becomes_a_decision(word, meaning):
    decision, problem = read_decision({"decision": word, "staff_name": " Priya ", "reason": "client phoned"})
    assert decision == {"decision": meaning, "staff_name": "Priya", "staff_reason": "client phoned"}
    assert problem == ""


@pytest.mark.parametrize("word", ["yes", "ok", "aprove", "Approve", "approved", "do not approve", "", None, True])
def test_only_the_exact_words_count(word):
    decision, problem = read_decision({"decision": word, "staff_name": "Priya", "reason": "client phoned"})
    assert decision is None and "exactly 'approve' or 'reject'" in problem


@pytest.mark.parametrize("word", ["approve", "reject"])
@pytest.mark.parametrize("missing, problem", [("staff_name", "name is missing"), ("reason", "reason is missing")])
def test_both_decisions_need_a_name_and_a_reason(word, missing, problem):
    answer = {"decision": word, "staff_name": "Priya", "reason": "client phoned"}
    answer[missing] = "   "
    decision, found = read_decision(answer)
    assert decision is None and problem in found


@pytest.mark.parametrize("answer", ["approve", None, True, ["approve"]])
def test_an_answer_without_a_name_and_reason_box_is_never_a_decision(answer):
    assert read_decision(answer)[0] is None


# ---------------- approved ----------------

def test_an_approved_block_writes_the_block_and_the_log(dbs):
    result = carry_out("case-1", BLOCK, YES, **dbs)
    assert result == {"status": "done", "message": "Card 7 is now blocked. Approved by Priya."}
    [(card_id, reason, approved_by, blocked_at, case_id)] = rows(
        dbs, "SELECT card_id, reason, approved_by, blocked_at, case_id FROM card_blocks")
    assert (card_id, reason, approved_by, case_id) == (7, "the card holder reported the card lost or stolen", "Priya", "case-1")
    assert blocked_at.startswith("2027-01-01 ")
    [(action, details, decision, staff, why)] = rows(
        dbs, "SELECT action, details, decision, staff_name, staff_reason FROM approval_log WHERE case_id = 'case-1'")
    assert (action, decision, staff, why) == ("block_card", "approved", "Priya", "client phoned")
    assert json.loads(details) == {"form": BLOCK["arguments"], "outcome": result["message"]}


def test_an_approved_refund_goes_into_the_account_from_the_database(dbs):
    result = carry_out("case-2", REFUND, YES, **dbs)
    assert result == {"status": "done", "message": "₹800.00 was refunded into account 50. Approved by Priya."}
    assert rows(dbs, "SELECT transaction_id, dispute_id, account_id, amount, reason, approved_by, case_id FROM refunds") == [
        (101, 1, 50, 800.0, "the goods never arrived", "Priya", "case-2")]  # no reason given: the dispute's reason
    assert counts(dbs) == (0, 1, 1)


# ---------------- rejected ----------------

@pytest.mark.parametrize("proposal", [BLOCK, REFUND])
def test_a_rejected_action_changes_nothing_but_is_logged(dbs, proposal):
    result = carry_out("case-3", proposal, NO, **dbs)
    assert result == {"status": "rejected", "message": "Nothing was changed: Ravi rejected it (no proof yet)."}
    assert counts(dbs) == (0, 0, 1)
    assert rows(dbs, "SELECT decision, staff_name, staff_reason FROM approval_log") == [("rejected", "Ravi", "no proof yet")]


# ---------------- things that changed while the case was waiting ----------------

@pytest.mark.parametrize("proposal, message", [(BLOCK, "card 7 is already blocked"), (REFUND, "already refunded")])
def test_two_approved_cases_for_the_same_thing_act_only_once(dbs, proposal, message):
    assert carry_out("case-4", proposal, YES, **dbs)["status"] == "done"
    second = carry_out("case-5", proposal, YES, **dbs)  # it was allowed when case 5 was proposed, but not any more
    assert second["status"] == "not_done" and message in second["message"]
    blocks, refunds, log = counts(dbs)
    assert (blocks + refunds, log) == (1, 2)  # done once, but both approvals are in the log


def test_the_same_case_answered_twice_counts_only_once(dbs):
    carry_out("case-6", BLOCK, NO, **dbs)
    again = carry_out("case-6", BLOCK, YES, **dbs)  # a second click cannot turn a "no" into a "yes"
    assert again == {"status": "not_done", "message": "Nothing was changed: this case was already rejected by Ravi."}
    assert counts(dbs) == (0, 0, 1)


def test_the_database_itself_refuses_a_second_block_even_if_the_rules_miss_it(dbs, monkeypatch):
    carry_out("case-7", BLOCK, YES, **dbs)
    monkeypatch.setattr(approval, "check_again", lambda *args: {
        "action": "block_card", "allowed": True, "problems": [], "proposal": BLOCK["arguments"], "facts": {"reason": "lost"}})
    second = carry_out("case-8", BLOCK, YES, **dbs)
    assert second["status"] == "not_done" and "the database refused it" in second["message"]
    assert counts(dbs) == (1, 0, 2)


def test_if_the_log_cannot_be_written_the_action_is_undone(dbs, monkeypatch):
    def broken_log(*args):
        raise RuntimeError("disk full")
    monkeypatch.setattr(approval, "write_log", broken_log)
    with pytest.raises(RuntimeError):
        carry_out("case-9", BLOCK, YES, **dbs)
    assert counts(dbs) == (0, 0, 0)  # never a blocked card that nobody can explain