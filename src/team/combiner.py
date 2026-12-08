"""The supervisor's last job: turn the desks' reply slips into ONE final answer for the person.

    clarify or out_of_scope   -> a fixed reply: no desk was asked, no AI call
    no slip answered          -> an honest "cannot answer" (or the desk's own question back)
    one slip answered         -> its answer is used as it is (no AI call)
    two slips answered        -> one AI call joins them, using only the facts on the slips

The code checks the joined answer: a number that is not on the slips (or in the question) means the AI added
something, so the two answers are simply shown one after the other instead.
Confidence = the lowest of the slips used: an answer is only as sure as its weakest part.

Run it:  python -m src.team.combiner   (two hand-made slips, 1 Groq call)
"""

import json
import re

from src.llm import ask_llm
from src.team.reply import CONFIDENCES, make_reply

OUT_OF_SCOPE = "I can only help with LedgerMind Demo Bank's own records and rules, so I cannot answer this question."
NOT_ANSWERED = "Neither the bank's records nor its policies answer this question."
NO_REPLY = "No desk replied to this question."

RULES = """You join two answers for an employee of LedgerMind Demo Bank into one short answer.

Rules:
1. Use only the facts in the two answers. Do not add, change or round any number, amount, date or time limit.
2. Answer in 1 to 3 full, plain sentences. Never reply with a number alone: say what each number counts.
   If one answer is a rule (a limit, a maximum, a time limit) that the count was checked against, name that rule.
3. Do not mention desks, databases, documents or "answer 1" and "answer 2".

Reply only with JSON: {"answer": "..."}"""

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def final_answer(question, route, status, answer, confidence=None, sources=(), problems=()):
    """What the person finally sees: one answer, how sure it is, and what it is based on."""
    return {"question": question, "route": route, "status": status, "answer": answer, "confidence": confidence,
            "sources": list(sources), "problems": list(problems)}


def lowest(confidences):
    """The least sure label: 'high' and 'medium' -> 'medium'."""
    return max(confidences, key=CONFIDENCES.index)


def plain_number(number):
    """'1,20,000' -> '120000' and '8,000.00' -> '8000': the same amount, written the same way."""
    number = number.replace(",", "")
    return number.rstrip("0").rstrip(".") if "." in number else number


def numbers_in(text):
    """Every number in a text, written plainly: '₹1,20,000 in 2026' -> {'120000', '2026'}."""
    return {plain_number(number) for number in NUMBER.findall(text)}


def join_answers(question, slips, ask=ask_llm, usage_log=None):
    """One AI call joins two answers. Returns (answer, problems); falls back to showing both answers."""
    side_by_side = " ".join(slip["answer"] for slip in slips)
    pieces = "\n".join(f"Answer {number}: {slip['answer']}" for number, slip in enumerate(slips, start=1))
    try:
        reply = ask(f"Question: {question}\n\n{pieces}", system=RULES, json_reply=True, usage_log=usage_log)
        joined = str(json.loads(reply).get("answer") or "").strip()
    except Exception as error:  # Groq down, broken JSON, a list instead of an object...
        return side_by_side, [f"the AI could not join the answers ({error}): shown one after the other"]
    if not joined:
        return side_by_side, ["the AI's joined answer was empty: shown one after the other"]
    added = numbers_in(joined) - numbers_in(side_by_side + " " + question)
    if added:
        return side_by_side, [f"the joined answer had numbers that are not on the slips ({', '.join(sorted(added))}): "
                              "shown one after the other"]
    return joined, []


def combine(question, decision, slips, ask=ask_llm, usage_log=None):
    """Turn the router's decision and the desks' slips into one final answer."""
    route = decision["route"]
    if route == "clarify":
        return final_answer(question, route, "needs_clarification", decision["clarifying_question"])
    if route == "out_of_scope":
        return final_answer(question, route, "cannot_answer", OUT_OF_SCOPE)
    if not slips:
        return final_answer(question, route, "error", NO_REPLY)

    answered = [slip for slip in slips if slip["status"] == "answered"]
    not_answered = [slip for slip in slips if slip["status"] != "answered"]
    if not answered:
        for slip in slips:
            if slip["status"] == "needs_clarification":
                return final_answer(question, route, "needs_clarification", slip["answer"])
        if all(slip["status"] == "error" for slip in slips):
            return final_answer(question, route, "error", " ".join(slip["answer"] for slip in slips))
        return final_answer(question, route, "cannot_answer", slips[0]["answer"] if len(slips) == 1 else NOT_ANSWERED)

    if len(answered) == 1:
        answer, problems = answered[0]["answer"], []
    else:
        answer, problems = join_answers(question, answered, ask=ask, usage_log=usage_log)
    confidence = lowest([slip["confidence"] for slip in answered])
    if route == "both" and not_answered:  # one half of a two-part question is missing
        answer += f" (Only part of the question could be answered: {not_answered[0]['answer']})"
        confidence = lowest([confidence, "medium"])
        problems.append("only part of the question was answered")
    return final_answer(question, route, "answered", answer, confidence,
                        [source for slip in answered for source in slip["sources"]], problems)


if __name__ == "__main__":
    question = "How many loans are running in debt, and what happens when a repayment is missed?"
    slips = [
        make_reply("sql", "How many loans are running in debt?", "answered", "The answer is 45 (loans running in debt).",
                   "high", ["SQL: SELECT COUNT(*) FROM loans WHERE status = 'running_in_debt'"]),
        make_reply("docs", "What happens when a repayment is missed?", "answered",
                   "If a repayment is missed, the loan status changes to running_in_debt, penalty interest is charged "
                   "on the missed amount, and a reminder letter is sent after 15 days.",
                   "medium", ["Loans Policy > Missed payments"]),
    ]
    usage = []
    final = combine(question, {"route": "both"}, slips, usage_log=usage)
    print("Question:  ", question)
    print("Answer:    ", final["answer"])
    print("Confidence:", final["confidence"])
    for source in final["sources"]:
        print("Source:    ", source)
    for problem in final["problems"]:
        print("Problem:   ", problem)
    print("Tokens:    ", sum(u["in"] for u in usage), "in,", sum(u["out"] for u in usage), "out")