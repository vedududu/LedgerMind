"""The staff desk: ask the team from the terminal, then approve or reject the actions that wait for a person.

    python -m scripts.staff_desk ask "Block card 380, the client says it was stolen."
    python -m scripts.staff_desk waiting                 every case that waits for a person
    python -m scripts.staff_desk answer case-1a2b3c4d    approve or reject one of them
    python -m scripts.staff_desk log                     every decision so far

Each command is a fresh start of the program: the waiting cases are kept in data/cases.db.
An approved action is written to data/actions.db for real (pretend money, pretend cards).
"""

import sys
from contextlib import closing

from src.actions.store import open_store
from src.team.supervisor import WAITING, answer_case, ask_supervisor, waiting_cases


def show(final):
    """Print one answer from the team."""
    print(f"[{final['status']}] {final['answer']}")
    for problem in final["problems"]:
        print("  note:", problem)


def ask(question):
    case = ask_supervisor(question)
    show(case["final"])
    if case["final"]["status"] == WAITING:
        print(f"\nTo answer it:  python -m scripts.staff_desk answer {case['case_id']}")


def list_waiting():
    cases = waiting_cases()
    print(f"{len(cases)} case(s) waiting")
    for case in cases:
        print(f"\n{case['case_id']}\n  asked:    {case['question']}\n  proposal: {case['message']}")


def answer(case_id):
    """Show the proposal, then ask the person until the answer is clear."""
    case = next((case for case in waiting_cases() if case["case_id"] == case_id), None)
    if case is None:
        print(f"{case_id} is not waiting for an answer.")
        return
    print(f"asked:    {case['question']}\nproposal: {case['message']}")
    for problem in case["problems"]:
        print("note:    ", problem)
    status = WAITING
    while status == WAITING:
        print()
        final = answer_case(case_id, {"decision": input("approve or reject? "), "staff_name": input("your name:         "),
                                      "reason": input("reason:            ")})["final"]
        show(final)
        status = final["status"]


def show_log():
    with closing(open_store()) as store:
        lines = store.execute("SELECT decided_at, case_id, action, decision, staff_name, staff_reason FROM approval_log").fetchall()
    print(f"{len(lines)} decision(s)")
    for line in lines:
        print("  " + " · ".join(line))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["ask", *words] if words:
            ask(" ".join(words))
        case ["waiting"]:
            list_waiting()
        case ["answer", case_id]:
            try:
                answer(case_id)
            except (KeyboardInterrupt, EOFError):  # Ctrl+C: the person is not ready to decide
                print("\nNothing was changed. The case is still waiting.")
        case ["log"]:
            show_log()
        case _:
            print(__doc__)