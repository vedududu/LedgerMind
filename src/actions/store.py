"""The action store: a small, separate database for everything the assistant may CHANGE.

The bank's main database (data/ledgermind.db) stays read-only for the whole assistant.
Actions write only here, in data/actions.db, and only after a person approves:
    disputes      MADE-UP: card payments that clients say are wrong (a fixed random sample)
    card_blocks   one row per blocked card        (written only after approval)
    refunds       one row per refunded payment    (written only after approval)
    approval_log  every decision, approved or rejected: who, when, what, why

Building it again would wipe the action history, so it refuses unless you say --reset.

Run it:  python -m src.actions.store            (first time)
         python -m src.actions.store --reset    (start again from an empty history)
"""

import random
import sqlite3
import sys
from datetime import date, timedelta

from src.sql_agent.schema_reader import DB_PATH, PROJECT_ROOT
from src.sql_agent.sql_writer import BANK_TODAY

ACTIONS_DB = PROJECT_ROOT / "data" / "actions.db"
DISPUTE_WINDOW_DAYS = 60  # from the Card Disputes and Refunds Policy
RANDOM_SEED = 42          # fixed seed: the made-up disputes are the same on every build
DISPUTE_REASONS = [
    "the client did not make the payment",
    "the client was charged twice for one purchase",
    "the amount is different from the receipt",
    "the goods never arrived",
]

SCHEMA = """
CREATE TABLE disputes (          -- MADE-UP sample of disputed card payments
    dispute_id     INTEGER PRIMARY KEY,
    transaction_id INTEGER NOT NULL UNIQUE,   -- a card payment in the main database
    raised_date    TEXT NOT NULL,             -- when the client raised it
    reason         TEXT NOT NULL
);
CREATE TABLE card_blocks (
    block_id    INTEGER PRIMARY KEY,
    card_id     INTEGER NOT NULL UNIQUE,      -- a card can be blocked only once
    reason      TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    blocked_at  TEXT NOT NULL,
    case_id     TEXT NOT NULL
);
CREATE TABLE refunds (
    refund_id      INTEGER PRIMARY KEY,
    transaction_id INTEGER NOT NULL UNIQUE,   -- each card payment can be refunded only once
    dispute_id     INTEGER NOT NULL REFERENCES disputes (dispute_id),
    account_id     INTEGER NOT NULL,          -- paid back into the account the payment came from
    amount         REAL NOT NULL CHECK (amount > 0),
    reason         TEXT NOT NULL,
    approved_by    TEXT NOT NULL,
    refunded_at    TEXT NOT NULL,
    case_id        TEXT NOT NULL
);
CREATE TABLE approval_log (
    log_id       INTEGER PRIMARY KEY,
    case_id      TEXT NOT NULL,
    action       TEXT NOT NULL CHECK (action IN ('block_card', 'refund_disputed_charge')),
    details      TEXT NOT NULL,               -- the proposal, as JSON
    decision     TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    staff_name   TEXT NOT NULL,
    staff_reason TEXT NOT NULL,
    decided_at   TEXT NOT NULL
);
"""


def make_disputes(main_db=DB_PATH, count=24, late=4, seed=RANDOM_SEED):
    """Pick made-up disputes from real card payments: `late` of them raised after the 60-day window."""
    today = date.fromisoformat(BANK_TODAY)
    main = sqlite3.connect(f"file:{main_db}?mode=ro", uri=True)  # read-only: the main database never changes
    payments = main.execute(
        "SELECT p.transaction_id, t.transaction_date FROM card_payments p "
        "JOIN transactions t USING (transaction_id) WHERE t.transaction_date >= ? ORDER BY p.transaction_id",
        ((today - timedelta(days=150)).isoformat(),)).fetchall()
    main.close()
    rng = random.Random(seed)
    disputes, used = [], set()
    for number in range(count):
        is_late = number < late
        lowest, highest = (DISPUTE_WINDOW_DAYS + 1, 90) if is_late else (1, DISPUTE_WINDOW_DAYS)
        while True:  # a payment old enough for this many days to have passed by the bank's today
            transaction_id, paid = rng.choice(payments)
            days = rng.randint(lowest, highest)
            raised = date.fromisoformat(paid) + timedelta(days=days)
            if transaction_id not in used and raised <= today:
                break
        used.add(transaction_id)
        disputes.append((transaction_id, raised.isoformat(), rng.choice(DISPUTE_REASONS)))
    rng.shuffle(disputes)  # so the late ones are not simply the first ids
    return disputes


def create_store(path=ACTIONS_DB, main_db=DB_PATH, reset=False):
    """Build an empty action store with the made-up disputes. Refuses to wipe an existing one unless reset."""
    if path.exists():
        if not reset:
            raise FileExistsError(f"{path} already holds the action history. Use --reset to start again.")
        path.unlink()
    store = sqlite3.connect(path)
    store.executescript(SCHEMA)
    store.executemany("INSERT INTO disputes (transaction_id, raised_date, reason) VALUES (?, ?, ?)", make_disputes(main_db))
    store.commit()
    return store


def open_store(path=ACTIONS_DB):
    """Open the action store. Never creates an empty one by accident (sqlite3 would)."""
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist. Build it first:  python -m src.actions.store")
    store = sqlite3.connect(path)
    store.execute("PRAGMA foreign_keys = ON")
    return store


if __name__ == "__main__":
    try:
        store = create_store(reset="--reset" in sys.argv)
    except FileExistsError as error:
        sys.exit(str(error))
    for (table,) in store.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
        print(f"{table:<13} {store.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]} rows")
    print("\nFirst 5 made-up disputes:")
    for row in store.execute("SELECT * FROM disputes LIMIT 5"):
        print("  ", row)
    print(f"\nSaved: {ACTIONS_DB}")