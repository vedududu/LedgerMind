"""Step 3.7: the whole team on fresh questions that are NOT in any exam set (a test day before going live).

For each question it prints the route, the order of the desks, every desk's slip and the final answer.
Nothing is graded by code: read each answer and judge it yourself.

Run it:  python -m scripts.try_supervisor   (about 25-30 Groq calls, a few minutes)
"""

import time
from collections import Counter

from src.team.supervisor import ask_supervisor

QUESTIONS = [
    "What is the average amount of loans that are running ok?",                             # sql
    "How many junior cards were issued in 2026?",                                           # sql
    "Within how many working days must the bank give a full written answer to a complaint?",  # docs
    "Does every account come with a cheque book?",                                          # docs, not in the policies
    "How many loans have a duration of 60 months, and can the duration be changed after the loan is granted?",  # both
    "How many card payments made with gold cards were above the classic card payment limit?",  # docs first
    "How many loans have a duration longer than the longest duration the policy allows?",   # docs first
    "How many card payments were above the payment limit for their card type?",             # docs first
    "Can you check that account for me?",                                                   # clarify
    "Can you write a short birthday message for my colleague?",                             # out of scope
]


def show(number, question, case, seconds):
    """Print one case: what the router chose, what each desk said, and the final answer."""
    decision, final = case["decision"], case["final"]
    order = " (docs first)" if decision.get("docs_first") else ""
    print(f"\n{number}. {question}")
    print(f"   route: {final['route']}{order} · desks: {' -> '.join(case['visited']) or 'none'} · {seconds:.1f} s")
    for slip in case["slips"]:
        print(f"   [{slip['agent']} desk] {slip['status']}: {slip['answer'][:160]}")
    print(f"   FINAL ({final['status']}, confidence {final['confidence'] or '-'}): {final['answer']}")
    for problem in decision.get("problems", []) + final["problems"]:
        print(f"   problem: {problem}")


if __name__ == "__main__":
    routes, start = Counter(), time.perf_counter()
    for number, question in enumerate(QUESTIONS, start=1):
        began = time.perf_counter()
        case = ask_supervisor(question)
        show(number, question, case, time.perf_counter() - began)
        routes[case["final"]["route"]] += 1
    print(f"\nRoutes: {dict(routes)} · total time {time.perf_counter() - start:.0f} s")