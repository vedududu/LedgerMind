"""The last step of an action: read the person's answer, then do it (or not) and write it down.

    the person's answer -> read_decision -> approved, rejected, or unclear (then they are asked again)
    approved -> the policy rules are checked AGAIN -> the block or refund + one log line, written together
    rejected -> one log line, nothing else

Why check again? The person may answer hours later, and the bank's records can change in between.
No AI in this file: nothing the AI writes can reach it without a person's "approve".

Run it:  python -m src.actions.approval   (a demo on a COPY of data/actions.db: the real one is not touched)
"""

import json
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from src.actions.rules import check_block, check_refund
from src.actions.store import ACTIONS_DB, open_store
from src.sql_agent.schema_reader import DB_PATH
from src.sql_agent.sql_writer import BANK_TODAY

DECISIONS = {"approve": "approved", "reject": "rejected"}  # the exact word the person types -> what the log says


def read_decision(answer):
    """Check the person's answer. Returns (decision, "") when it is clear, or (None, what is wrong)."""
    if not isinstance(answer, dict):
        return None, "The answer must hold a decision, a staff name and a reason."
    word, name, reason = (str(answer.get(key) or "").strip() for key in ("decision", "staff_name", "reason"))
    if word not in DECISIONS:
        return None, f"Type exactly 'approve' or 'reject', not {word!r}."
    if not name:
        return None, "The staff member's name is missing."
    if not reason:
        return None, "The reason is missing: the policy says it must be logged for both decisions."
    return {"decision": DECISIONS[word], "staff_name": name, "staff_reason": reason}, ""


def bank_now():
    """The bank's pretend date with the real clock time: '2027-01-01 14:32:05'."""
    return f"{BANK_TODAY} {datetime.now():%H:%M:%S}"


def check_again(proposal, main_db, store_path):
    """Run the policy rules once more on the form the AI filled in."""
    form = proposal["arguments"]
    if proposal["action"] == "block_card":
        return check_block(form["card_id"], form["reason_code"], form["note"] or "", main_db, store_path)
    return check_refund(form["transaction_id"], form["amount"], form["reason"] or "", main_db, store_path)


def write_action(store, case_id, checked, staff_name):
    """Write the block or the refund. The account, dispute and reason come from the checked facts."""
    asked, facts = checked["proposal"], checked["facts"]
    if checked["action"] == "block_card":
        store.execute("INSERT INTO card_blocks (card_id, reason, approved_by, blocked_at, case_id) VALUES (?, ?, ?, ?, ?)",
                      (asked["card_id"], facts["reason"], staff_name, bank_now(), case_id))
        return f"Card {asked['card_id']} is now blocked."
    store.execute("INSERT INTO refunds (transaction_id, dispute_id, account_id, amount, reason, approved_by, refunded_at, case_id) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (asked["transaction_id"], facts["dispute_id"], facts["refund_to_account"], asked["amount"],
                   asked["reason"] or facts["dispute_reason"], staff_name, bank_now(), case_id))
    return f"₹{asked['amount']:,.2f} was refunded into account {facts['refund_to_account']}."


def write_log(store, case_id, proposal, decision, outcome):
    """One line in the approval log: what was proposed, who decided what, why, and what happened."""
    details = json.dumps({"form": proposal["arguments"], "outcome": outcome}, ensure_ascii=False)
    store.execute("INSERT INTO approval_log (case_id, action, details, decision, staff_name, staff_reason, decided_at) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (case_id, proposal["action"], details, decision["decision"], decision["staff_name"],
                   decision["staff_reason"], bank_now()))


def carry_out(case_id, proposal, decision, main_db=DB_PATH, store_path=ACTIONS_DB):
    """Do what the person decided. Returns {"status": "done", "rejected" or "not_done", "message": ...}."""
    name = decision["staff_name"]
    with closing(open_store(store_path)) as store:
        earlier = store.execute("SELECT decision, staff_name FROM approval_log WHERE case_id = ?", (case_id,)).fetchone()
        if earlier:  # the same case answered twice, for example a double click
            return {"status": "not_done", "message": f"Nothing was changed: this case was already {earlier[0]} by {earlier[1]}."}

        if decision["decision"] != "approved":
            message = f"Nothing was changed: {name} rejected it ({decision['staff_reason']})."
            with store:
                write_log(store, case_id, proposal, decision, message)
            return {"status": "rejected", "message": message}

        checked = check_again(proposal, main_db, store_path)
        problems = checked["problems"]
        if checked["allowed"]:
            try:
                with store:  # both rows are saved, or neither
                    message = write_action(store, case_id, checked, name) + f" Approved by {name}."
                    write_log(store, case_id, proposal, decision, message)
                return {"status": "done", "message": message}
            except sqlite3.IntegrityError as error:  # someone else did it a moment ago
                problems = [f"the database refused it ({error})"]

        message = f"Nothing was changed, although {name} approved it: " + "; ".join(problems) + "."
        with store:
            write_log(store, case_id, proposal, decision, message)
        return {"status": "not_done", "message": message}


if __name__ == "__main__":
    block = {"action": "block_card", "arguments": {"card_id": 380, "reason_code": "lost_or_stolen", "note": "stolen"}}
    refund = {"action": "refund_disputed_charge",
              "arguments": {"transaction_id": 588950, "amount": 4000, "reason": "charged the wrong amount"}}
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "actions_copy.db"
        shutil.copy(ACTIONS_DB, copy)
        for case_id, proposal, answer in [
            ("demo-1", block, {"decision": "yes ok", "staff_name": "Priya", "reason": "client phoned"}),
            ("demo-1", block, {"decision": "approve", "staff_name": "Priya", "reason": "client phoned"}),
            ("demo-2", block, {"decision": "approve", "staff_name": "Ravi", "reason": "client phoned again"}),
            ("demo-3", refund, {"decision": "reject", "staff_name": "Ravi", "reason": "waiting for the receipt"}),
        ]:
            print(f"\n{case_id}: {proposal['action']} · {answer['staff_name']} says {answer['decision']!r}")
            decision, problem = read_decision(answer)
            if problem:
                print("  ASK AGAIN:", problem)
                continue
            result = carry_out(case_id, proposal, decision, store_path=copy)
            print(f"  {result['status']}: {result['message']}")
        with closing(open_store(copy)) as store:
            for table in ("card_blocks", "refunds", "approval_log"):
                print(f"\n{table}:")
                for row in store.execute(f"SELECT * FROM {table}"):
                    print("  ", row)