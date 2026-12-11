"""The guard with a stopwatch: one row for every desk that worked on a case.

    a desk gets a case -> the guard starts his watch -> the desk works -> the guard writes one row
    (which desk, how long, how many AI tokens, what happened)

The rows go into data/trace.db. The golden rule: the guard may watch, but he never gets in the way.
If he cannot write his row, the desk's work still goes on.

Run it:  python -m src.team.trace                   (the newest case)
         python -m src.team.trace case-1a2b3c4d     (one case)
"""

import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime

from langgraph.errors import GraphInterrupt

from src.cost import cost_in_paise
from src.llm import token_meter
from src.sql_agent.schema_reader import PROJECT_ROOT

FOOTNOTE = "paise: about what this costs on the paid plan (100 paise = 1 rupee). On our free plan it costs 0."
TRACE_DB = PROJECT_ROOT / "data" / "trace.db"
COLUMNS = ("case_id", "question", "desk", "started_at", "seconds", "ai_calls", "tokens_in", "tokens_out", "what_happened")
SCHEMA = """
CREATE TABLE IF NOT EXISTS steps (
    step_id       INTEGER PRIMARY KEY,
    case_id       TEXT NOT NULL,
    question      TEXT NOT NULL,
    desk          TEXT NOT NULL,
    started_at    TEXT NOT NULL,   -- the computer's real clock, not the bank's pretend date
    seconds       REAL NOT NULL,
    ai_calls      INTEGER NOT NULL,
    tokens_in     INTEGER NOT NULL,   -- what the AI read
    tokens_out    INTEGER NOT NULL,   -- what the AI wrote
    what_happened TEXT NOT NULL
)
"""


def describe(update):
    """What a desk did, in one line, read from what it put into the case file."""
    if "decision" in update:  # the supervisor
        order = ", docs first" if update["decision"].get("docs_first") else ""
        return f"route: {update['decision']['route']}{order}"
    if "slips" in update:  # the SQL desk or the docs desk
        slip = update["slips"][-1]
        sure = f" ({slip['confidence']})" if slip["confidence"] else ""
        return f"{slip['status']}{sure}: {slip['answer']}"
    if "approval" in update:  # a person answered
        answer = update["approval"]
        return f"{answer['decision']} by {answer['staff_name']}" if answer else f"unclear: {update['approval_problem']}"
    return f"{update['final']['status']}: {update['final']['answer']}"  # combine, the actions desk, carry_out


def write_row(trace_db, case, desk, started_at, seconds, used, what_happened):
    """Add one row to the trace file (and make the file, the first time)."""
    row = (case["case_id"], case["question"], desk, started_at, round(seconds, 3),
           used["calls"], used["in"], used["out"], what_happened)
    with closing(sqlite3.connect(trace_db, timeout=1)) as store, store:
        store.execute(SCHEMA)
        store.execute(f"INSERT INTO steps ({', '.join(COLUMNS)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)


def watched(desk, work, trace_db):
    """Put a guard next to a desk. The desk works exactly as before."""

    def desk_with_guard(case):
        started_at, clock = datetime.now().isoformat(" ", "seconds"), time.perf_counter()

        def note(read_result):
            try:
                write_row(trace_db, case, desk, started_at, time.perf_counter() - clock, used, read_result())
            except Exception as error:  # his pen broke: say so, but never stop the desk
                print(f"trace: could not note {desk} ({error})", file=sys.stderr)

        try:
            with token_meter() as used:  # count every AI call the desk makes
                update = work(case)
        except GraphInterrupt:  # not a mistake: the desk waits for a person
            note(lambda: "paused: waiting for a person")
            raise
        except Exception as error:
            note(lambda: f"crashed: {error}")
            raise
        note(lambda: describe(update))
        return update

    return desk_with_guard


def read(sql, values, trace_db):
    """Ask the trace file something. The answer is a list of rows."""
    if not trace_db.exists():  # sqlite3 would quietly make an empty file
        return []
    with closing(sqlite3.connect(trace_db)) as store:
        store.row_factory = sqlite3.Row
        return [dict(row) for row in store.execute(sql, values)]


def steps_of(case_id=None, trace_db=TRACE_DB):
    """The rows of one case, in order. Without a case id: the newest case."""
    if case_id is None:
        newest = read("SELECT case_id FROM steps ORDER BY step_id DESC LIMIT 1", (), trace_db)
        case_id = newest[0]["case_id"] if newest else ""
    return read("SELECT * FROM steps WHERE case_id = ? ORDER BY step_id", (case_id,), trace_db)


def all_cases(trace_db=TRACE_DB):
    """One row for each case, with its totals. The case that was worked on last comes first."""
    return read("SELECT case_id, question, MIN(started_at) AS started_at, SUM(seconds) AS seconds, "
                "SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out "
                "FROM steps GROUP BY case_id ORDER BY MAX(step_id) DESC", (), trace_db)


def by_desk(trace_db=TRACE_DB):
    """One row for each desk: how often it worked, and its averages for one job."""
    return read("SELECT desk, COUNT(*) AS jobs, AVG(seconds) AS seconds, "
                "AVG(tokens_in) AS tokens_in, AVG(tokens_out) AS tokens_out "
                "FROM steps GROUP BY desk ORDER BY desk", (), trace_db)


def priced(rows):
    """The same rows, each with its cost in paise."""
    return [{**row, "paise": cost_in_paise(row["tokens_in"], row["tokens_out"])} for row in rows]

def totals(steps):
    """Everything the desks of one case used, added up."""
    return {name: sum(step[name] for step in steps) for name in ("seconds", "ai_calls", "tokens_in", "tokens_out")}


def report(steps):
    """One case as lines of text: a row for each desk, and the total."""
    lines = [f"{steps[0]['case_id']}: {steps[0]['question']}", "",
             f"{'desk':<16} {'seconds':>7} {'AI calls':>9} {'tokens in':>10} {'tokens out':>11} {'paise':>6}   what happened"]
    named = [{**step, "desk": f"{number}. {step['desk']}"} for number, step in enumerate(steps, start=1)]
    for row in named + [{**totals(steps), "desk": "TOTAL", "what_happened": ""}]:
        paise = cost_in_paise(row["tokens_in"], row["tokens_out"])
        lines.append(f"{row['desk']:<16} {row['seconds']:>7.1f} {row['ai_calls']:>9} {row['tokens_in']:>10,} "
                     f"{row['tokens_out']:>11,} {paise:>6.1f}   {row['what_happened']}".rstrip())
    return "\n".join(lines + ["", FOOTNOTE])


if __name__ == "__main__":
    steps = steps_of(sys.argv[1] if len(sys.argv) > 1 else None)
    print(report(steps) if steps else "No trace found.")