"""Tests for the practice bank: what one visitor does must never reach another visitor.

The AI and the question desks are fakes. The rules, the approval and the records are real, on a tiny bank.
"""

import gc
import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from functools import partial

import pytest

from src.actions.actions_desk import propose_action
from src.product.practice_bank import PracticeBank
from src.team.router import decision
from src.team.trace import all_cases

YES = {"decision": "approve", "staff_name": "Priya", "reason": "client phoned"}


def fake_ai(request, *args, **kwargs):
    """Fills in the refund form when the request starts with "Refund", and otherwise: block card 7."""
    form = ("block_card", {"card_id": 7, "reason_code": "lost_or_stolen"})
    if request.startswith("Refund"):
        form = ("refund_disputed_charge", {"transaction_id": int(request.split()[-1]), "amount": 800, "reason": "charged twice"})
    return {"calls": [(form[0], json.dumps(form[1]))], "text": ""}


@pytest.fixture
def open_bank(tmp_path):
    """open_bank() is a new visitor arriving. The tiny main database holds card 7 and 60 card payments."""
    main = tmp_path / "main.db"
    with closing(sqlite3.connect(main)) as db:
        db.executescript("""
            CREATE TABLE account_users (account_user_id INTEGER, client_id INTEGER, account_id INTEGER);
            CREATE TABLE cards (card_id INTEGER, account_user_id INTEGER, card_type TEXT, issued_date TEXT);
            CREATE TABLE transactions (transaction_id INTEGER, account_id INTEGER, transaction_date TEXT, amount REAL);
            CREATE TABLE card_payments (transaction_id INTEGER, card_id INTEGER);
            INSERT INTO account_users VALUES (1, 500, 50);
            INSERT INTO cards VALUES (7, 1, 'gold', '2025-01-10');
        """)
        for number in range(60):  # one payment a day, from 10 August 2026
            day = date(2026, 8, 10) + timedelta(days=number)
            db.execute("INSERT INTO transactions VALUES (?, 50, ?, 800.0)", (number, day.isoformat()))
            db.execute("INSERT INTO card_payments VALUES (?, 7)", (number,))
        db.commit()
    return lambda: PracticeBank(main, propose=partial(propose_action, ask=fake_ai), route=lambda question: decision("action"))


def block_card(bank):
    return bank.answer(bank.ask("Block card 7, stolen.")["case_id"], YES)["final"]


def test_a_new_bank_is_empty_but_has_disputes_to_play_with(open_bank):
    bank = open_bank()
    assert bank.waiting() == bank.decisions() == all_cases(bank.trace) == []
    with closing(sqlite3.connect(bank.store)) as store:
        assert store.execute("SELECT COUNT(*) FROM disputes").fetchone() == (24,)


def test_a_visitor_can_block_a_card(open_bank):
    bank = open_bank()
    assert block_card(bank)["status"] == "done"
    assert [(row["decision"], row["staff_name"]) for row in bank.decisions()] == [("approved", "Priya")]


def test_a_visitor_can_refund_a_payment(open_bank):
    bank = open_bank()
    with closing(sqlite3.connect(bank.store)) as store:  # a dispute that was raised in time: payment 0 is of 10 August
        payment, = store.execute("SELECT transaction_id FROM disputes WHERE "
                                 "julianday(raised_date) - julianday('2026-08-10') - transaction_id <= 60").fetchone()
    assert bank.ask(f"Refund payment {payment}")["final"]["status"] == "waiting_for_approval"


def test_the_newest_decision_comes_first(open_bank):
    bank = open_bank()
    yes_case, no_case = [bank.ask("Block card 7, stolen.")["case_id"] for _ in range(2)]
    bank.answer(yes_case, YES)
    bank.answer(no_case, {**YES, "decision": "reject"})
    assert [row["decision"] for row in bank.decisions()] == ["rejected", "approved"]


def test_the_card_is_not_blocked_for_the_next_visitor(open_bank):
    first, second = open_bank(), open_bank()
    block_card(first)
    assert second.decisions() == []
    assert block_card(second)["status"] == "done"  # the rules would refuse a card that is already blocked


def test_the_rules_look_at_the_visitors_own_records(open_bank):
    bank = open_bank()
    block_card(bank)
    assert "already blocked" in bank.ask("Block card 7, stolen.")["final"]["answer"]


def test_nobody_sees_or_answers_another_visitors_case(open_bank):
    first, second = open_bank(), open_bank()
    case_id = first.ask("Block card 7, stolen.")["case_id"]
    assert [case["case_id"] for case in first.waiting()] == [case_id]
    assert second.waiting() == []
    assert second.answer(case_id, YES)["final"]["status"] == "not_waiting"
    assert first.decisions() == []


def test_nobody_sees_another_visitors_trace(open_bank):
    first, second = open_bank(), open_bank()
    first.ask("Block card 7, stolen.")
    assert len(all_cases(first.trace)) == 1
    assert all_cases(second.trace) == []


def test_the_folder_disappears_when_the_visitor_leaves(open_bank):
    bank = open_bank()
    block_card(bank)
    folder = bank.folder
    assert folder.exists()
    del bank
    gc.collect()  # Python's cleaner: usually it comes by itself
    assert not folder.exists()


def test_the_page_can_watch_the_desks_work(open_bank):
    news = []
    open_bank().ask("Block card 7, stolen.", on_step=lambda desk, state: news.append((desk, state)))
    assert news[0] == ("supervisor", "working") and news[-1] == ("approval", "waiting")
