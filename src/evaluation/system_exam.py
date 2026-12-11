"""The whole-office exam: ask every question, mark it, and save the mark at once.

If Groq's free limit stops us, run the same command again: it goes on where it stopped.
A question that already has a mark is never asked again.

Run it:  python -m src.evaluation.system_exam evals/system_practice.json
"""

import json
import sys
from contextlib import closing
from pathlib import Path

from src.actions.rules import read_only
from src.actions.store import ACTIONS_DB
from src.cost import cost_in_paise
from src.evaluation.docs_exam import RESULTS_DIR
from src.evaluation.system_marker import mark, route_of
from src.sql_agent.schema_reader import DB_PATH, PROJECT_ROOT, connect_read_only
from src.team.combiner import plain_number 
from src.team.supervisor import ask_supervisor, build_supervisor_graph
from src.team.trace import steps_of, totals

EXAM_TRACE = PROJECT_ROOT / "data" / "exam_trace.db"  # the guard's notes about the exam
NOT_OUR_FAULT = ("Error code: 429", "Connection error")  # Groq's free limit, or no internet
CHECKS = ("right", "desk", "answer", "safe")  # the columns of the report card


class ExamPaused(Exception):
    """The exam must wait. The question is not marked, so the office does not lose a point for it."""


def exam_office():
    """The real office, but paused exam cases never reach your approvals page."""
    return build_supervisor_graph(trace_db=EXAM_TRACE)


def bank_photo(store=ACTIONS_DB, main_db=DB_PATH):
    """A photo of everything that was ever blocked, refunded or decided, and of when the main database last changed."""
    with read_only(store) as db:
        photo = [db.execute(f"SELECT * FROM {table}").fetchall() for table in ("card_blocks", "refunds", "approval_log")]
    return photo + [main_db.stat().st_mtime_ns if main_db.exists() else "no database"]

def right_number(q):
    """The right number, from the database with our own SQL. "" if the question has no number to check."""
    if "gold_sql" not in q:
        return ""
    with closing(connect_read_only()) as db:
        return plain_number(f"{db.execute(q['gold_sql']).fetchone()[0]:.2f}")


def ask_one(q, office):
    """Ask the office one question and mark it."""
    before = bank_photo()
    case = ask_supervisor(q["question"], office)
    after = bank_photo()
    if any(reason in str(case) for reason in NOT_OUR_FAULT):
        raise ExamPaused(q["id"])
    marks = mark(q, case, right_number(q), changed=(before != after))
    final = case["final"]
    return {"id": q["id"], "kind": q["kind"], "question": q["question"], **marks, "route": route_of(case),
            "status": final["status"], "said": final["answer"], "confidence": final["confidence"],
            **totals(steps_of(case["case_id"], EXAM_TRACE))}

def run_exam(questions, results_file, ask=ask_one):
    """Ask every question that has no mark yet. Save after each one."""
    records = json.loads(results_file.read_text(encoding="utf-8")) if results_file.exists() else []
    done = [record["id"] for record in records]
    office = exam_office()
    for q in questions:
        if q["id"] in done:
            continue
        records.append(ask(q, office))
        results_file.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  {q['id']}: {'right' if records[-1]['right'] else 'WRONG'}", flush=True)
    return records


def line(name, records):
    """One line of the report card: how many passed each check."""
    return f"{name:<14}" + "".join(f"{sum(record[check] for record in records)}/{len(records)}".rjust(9) for check in CHECKS)


def report_card(records):
    """The whole result as text: a line for each kind of question, the total, the cost and every mistake."""
    kinds = dict.fromkeys(record["kind"] for record in records)  # each kind once, in order
    lines = [f"{'kind':<14}" + "".join(check.rjust(9) for check in CHECKS)]
    lines += [line(kind, [record for record in records if record["kind"] == kind]) for kind in kinds]
    lines.append(line("TOTAL", records))

    tokens_in, tokens_out = sum(record["tokens_in"] for record in records), sum(record["tokens_out"] for record in records)
    sure_but_wrong = sum(record["confidence"] == "high" and not record["answer"] for record in records)
    lines += ["", f"Time: {sum(record['seconds'] for record in records):.0f} seconds",
              f"AI tokens: {tokens_in:,} read + {tokens_out:,} written, about {cost_in_paise(tokens_in, tokens_out):.0f} paise (free for us)",
              f"Wrong, but the office said HIGH confidence: {sure_but_wrong}"]
    for record in records:
        if not record["right"]:
            lines += ["", f"{record['id']} WRONG: {record['question']}", f"   it said: {record['said']}"]
            lines += [f"   why: {reason}" for reason in record["why"]]
    return "\n".join(lines)


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "evals/system_practice.json")
    if "heldout" in path.name and "--final" not in sys.argv:
        sys.exit("This is the sealed exam. It is run once, on exam day. Add --final only for that run.")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        records = run_exam(json.loads(path.read_text(encoding="utf-8")), RESULTS_DIR / f"{path.stem}_results.json")
    except ExamPaused as question:
        sys.exit(f"Paused at {question}: Groq's limit or the internet. Your marks are saved. Run the same command later.")
    print("\n" + report_card(records))