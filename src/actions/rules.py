"""The policy rules as code: is a proposed card block or refund allowed?

No AI here. These checks run on every proposal BEFORE a person is asked to approve it,
so a proposal that breaks a policy rule never even reaches the approval screen.
The facts (card owner, payment amount, account, dates) are always looked up here,
never taken from the AI. The main database is opened read-only.

Rules from data/policies/fraud_and_card_blocking.md:
    - the card must exist and must not be blocked already (a block cannot be undone)
    - only four reasons are allowed; never only because the account is overdrawn or a loan payment is late
Rules from data/policies/card_disputes_and_refunds.md:
    - only a card payment, and only one with a dispute raised within 60 days of the payment
    - never more than the original payment; each payment refunded only once
    - paid back into the same account the payment came from
    - refunds above ₹2,000 need a written reason

Run it:  python -m src.actions.rules   (checks a few real examples, no AI)
"""

import math
import sqlite3
from contextlib import closing
from datetime import date

from src.actions.store import ACTIONS_DB, DISPUTE_WINDOW_DAYS, open_store
from src.sql_agent.schema_reader import DB_PATH

BLOCK_REASONS = {
    "lost_or_stolen": "the card holder reported the card lost or stolen",
    "payment_not_made_by_holder": "the card holder reported a payment they did not make",
    "fraud_signs_client_unreachable": "clear warning signs of fraud, and the client could not be reached by phone within 2 hours",
    "police_or_court_order": "the police or a court asked the bank to block it",
}
NOT_A_BLOCK_REASON = ("A card may only be blocked for one of these reasons: " + "; ".join(BLOCK_REASONS.values())
                      + ". It must not be blocked only because the account is overdrawn or a loan payment is late.")
REASON_NEEDED_ABOVE = 2000  # rupees


def read_only(path):
    """Open a database read-only, and close it after the `with` block."""
    return closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True))


def is_id(value):
    """A real whole number above 0. True/False, '12' and 1.5 do not count."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def is_amount(value):
    """A real number above 0 with at most 2 decimals. True/False, '100', NaN and infinity do not count."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            and value > 0 and round(value, 2) == value)


def check_result(action, proposal, facts, problems):
    """The answer of every check: allowed only when there are no problems."""
    return {"action": action, "allowed": not problems, "proposal": proposal, "facts": facts, "problems": problems}


def check_block(card_id, reason_code, note="", main_db=DB_PATH, store_path=ACTIONS_DB):
    """May this card be blocked, for this reason?"""
    proposal = {"card_id": card_id, "reason_code": reason_code, "note": note}
    if not is_id(card_id):
        return check_result("block_card", proposal, {}, [f"the card id must be a whole number above 0, not {card_id!r}"])
    with read_only(main_db) as main:
        card = main.execute(
            "SELECT c.card_type, c.issued_date, u.account_id, u.client_id FROM cards c "
            "JOIN account_users u USING (account_user_id) WHERE c.card_id = ?", (card_id,)).fetchone()
    if card is None:
        return check_result("block_card", proposal, {}, [f"card {card_id} does not exist"])
    facts = dict(zip(("card_type", "issued_date", "account_id", "client_id"), card))

    problems = []
    with closing(open_store(store_path)) as store:
        blocked = store.execute("SELECT blocked_at, approved_by FROM card_blocks WHERE card_id = ?", (card_id,)).fetchone()
    if blocked:
        problems.append(f"card {card_id} is already blocked (on {blocked[0]}, approved by {blocked[1]}); a block cannot be undone or repeated")
    if reason_code in BLOCK_REASONS:
        facts["reason"] = BLOCK_REASONS[reason_code]
    else:
        problems.append(f"{reason_code!r} is not an allowed reason. {NOT_A_BLOCK_REASON}")
    return check_result("block_card", proposal, facts, problems)


def check_refund(transaction_id, amount, reason="", main_db=DB_PATH, store_path=ACTIONS_DB):
    """May this card payment be refunded, for this amount?"""
    proposal = {"transaction_id": transaction_id, "amount": amount, "reason": reason}
    if not is_id(transaction_id):
        return check_result("refund_disputed_charge", proposal, {},
                            [f"the transaction id must be a whole number above 0, not {transaction_id!r}"])
    with read_only(main_db) as main:
        payment = main.execute(
            "SELECT t.transaction_date, t.amount, t.account_id, p.card_id FROM card_payments p "
            "JOIN transactions t USING (transaction_id) WHERE p.transaction_id = ?", (transaction_id,)).fetchone()
    if payment is None:
        return check_result("refund_disputed_charge", proposal, {},
                            [f"transaction {transaction_id} is not a card payment; only card payments can be disputed and refunded"])
    paid_on, paid, account_id, card_id = payment
    facts = {"paid_on": paid_on, "payment_amount": paid, "card_id": card_id, "refund_to_account": account_id}

    problems = []
    with closing(open_store(store_path)) as store:
        dispute = store.execute("SELECT dispute_id, raised_date, reason FROM disputes WHERE transaction_id = ?",
                                (transaction_id,)).fetchone()
        refunded = store.execute("SELECT refunded_at, amount, approved_by FROM refunds WHERE transaction_id = ?",
                                 (transaction_id,)).fetchone()
    if dispute is None:
        problems.append("there is no dispute for this payment; a refund needs a dispute first")
    else:
        days = (date.fromisoformat(dispute[1]) - date.fromisoformat(paid_on)).days
        facts.update(dispute_id=dispute[0], dispute_raised=dispute[1], days_to_dispute=days, dispute_reason=dispute[2])
        if days > DISPUTE_WINDOW_DAYS:
            problems.append(f"the dispute was raised {days} days after the payment; the limit is {DISPUTE_WINDOW_DAYS} days "
                            "(exceptions for a hospital stay or a fraud case are decided by staff, not by the assistant)")
    if refunded:
        problems.append(f"this payment was already refunded (₹{refunded[1]:,.2f} on {refunded[0]}, approved by {refunded[2]})")
    if not is_amount(amount):
        problems.append(f"the amount must be a number above 0 with at most 2 decimals, not {amount!r}")
    else:
        if amount > paid:
            problems.append(f"₹{amount:,.2f} is more than the original payment of ₹{paid:,.2f}")
        if amount > REASON_NEEDED_ABOVE and not (isinstance(reason, str) and reason.strip()):
            problems.append(f"refunds above ₹{REASON_NEEDED_ABOVE:,} need a written reason")
    return check_result("refund_disputed_charge", proposal, facts, problems)


def show(checked):
    """Print one check in a few readable lines."""
    print(f"\n{checked['action']} {checked['proposal']}")
    print("  ALLOWED" if checked["allowed"] else "  NOT ALLOWED")
    for problem in checked["problems"]:
        print("   -", problem)
    if checked["facts"]:
        print("   facts:", checked["facts"])


if __name__ == "__main__":
    show(check_block(380, "lost_or_stolen", "client phoned: wallet stolen"))
    show(check_block(380, "account_overdrawn"))
    show(check_block(5000, "lost_or_stolen"))
    show(check_refund(588950, 4000.0, "receipt shows ₹400, not ₹4,000"))
    show(check_refund(588950, 5000.0, "receipt shows ₹400"))
    show(check_refund(337745, 3100.0, "client did not make it"))
    show(check_refund(1131519, 800.0))
    show(check_refund(1, 100.0))