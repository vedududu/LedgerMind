"""A practice bank: every visitor of the website gets one of their own.

The desks, the rules and the bank's main database are the real ones (the main database is read-only for everyone).
But the card blocks, refunds, waiting cases and trace belong to one visitor only, in a temporary folder
that disappears when the visitor leaves.

Run it:  python -m src.product.practice_bank   (two visitors; the first one blocks a card)
"""

import shutil
import sqlite3
import tempfile
import weakref
from contextlib import closing
from functools import partial
from pathlib import Path

from src.actions.actions_desk import propose_action
from src.actions.approval import carry_out
from src.actions.rules import check_block, check_refund
from src.actions.store import ACTIONS_DB, create_store, open_store
from src.sql_agent.schema_reader import DB_PATH
from src.team.supervisor import answer_case, ask_supervisor, build_supervisor_graph, waiting_cases


class PracticeBank:
    """One visitor's bank. Any desk can be swapped for a fake in tests."""

    def __init__(self, main_db=DB_PATH, propose=propose_action, **desks):
        self.folder = Path(tempfile.mkdtemp(prefix="ledgermind-"))
        weakref.finalize(self, shutil.rmtree, self.folder, ignore_errors=True)  # the visitor left: delete the folder
        self.store, self.trace = self.folder / "actions.db", self.folder / "trace.db"
        create_store(self.store, main_db).close()

        mine = {"main_db": main_db, "store_path": self.store}  # this visitor's records, never anybody else's
        propose = partial(propose, block=partial(check_block, **mine), refund=partial(check_refund, **mine))
        self.team = build_supervisor_graph(propose=propose, act=partial(carry_out, **mine), trace_db=self.trace, **desks)

    def ask(self, question, on_step=None):
        return ask_supervisor(question, app=self.team, on_step=on_step)

    def waiting(self):
        return waiting_cases(app=self.team)

    def answer(self, case_id, answer):
        return answer_case(case_id, answer, app=self.team)

    def decisions(self):
        return decisions_in(self.store)


def decisions_in(store_path):
    """Every approve or reject in these records, newest first."""
    with closing(open_store(store_path)) as store:
        store.row_factory = sqlite3.Row
        return [dict(row) for row in store.execute("SELECT * FROM approval_log ORDER BY log_id DESC")]


if __name__ == "__main__":
    first, second = PracticeBank(), PracticeBank()
    case = first.ask("Block card 100, the client says it was stolen.")
    print("First visitor asks:    ", case["final"]["answer"])
    done = first.answer(case["case_id"], {"decision": "approve", "staff_name": "Visitor 1", "reason": "client phoned"})
    print("First visitor says yes:", done["final"]["answer"])
    print()
    print("Decisions of the first visitor: ", len(first.decisions()))
    print("Decisions of the second visitor:", len(second.decisions()))
    print("Decisions in your own records:  ", len(decisions_in(ACTIONS_DB)))