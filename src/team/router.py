"""The supervisor's first job: read a question and choose the route, i.e. which desk(s) should answer it.

    question -> the AI (one small Groq call: no database schema, no policy text) -> a checked decision

The AI chooses, and the code checks the choice anyway:
  - a broken reply or an unknown route  -> "both" (the safe choice: nothing is lost, it only costs more)
  - "both" without a part for each desk -> each desk gets the whole question
  - "sql" or "docs"                     -> the desk gets the person's own words, never a rewritten question
  - "clarify" with no question written  -> a standard question back
  - "action"                            -> the actions desk gets the person's own words (it only PROPOSES an action)
  - "docs_first" counts only if it is a real true: the rules desk goes first and the SQL desk gets the rule

Run it:  python -m src.team.router "How many loans are running in debt?"   (1 Groq call)
"""

import json
import sys

from src.llm import AIBusy, ask_llm

ROUTES = ("sql", "docs", "both", "clarify", "out_of_scope", "action")
SAFE_ROUTE = "both"
ASK_BACK = "Could you tell me a bit more: which client, account, card, loan or rule do you mean, and what would you like to know?"

RULES = """You are the supervisor of LedgerMind Demo Bank's back-office assistant. Bank staff ask questions.
You never answer them yourself. You only decide who should answer, or who should prepare what they ask for:

- "sql": the answer comes from the bank's RECORDS (its database): counts, totals, averages, lists, top-N, dates
  and amounts about clients, districts, accounts, owners and authorised users, cards, card payments, merchants,
  transactions (including fees, interest and penalty interest actually charged) and loans (amount, duration, status).
- "docs": the answer is a RULE written in the bank's policy documents: fees and charges, card types and limits,
  card disputes and refunds, fraud and card blocking, loan rules, accounts and KYC, complaints.
- "both": the question asks for something from the records AND a rule. Split it into two parts that each make sense
  alone: "sql_question" (the records part) and "docs_question" (the rules part). Keep each part short and in the
  person's own words; do not add details they did not ask for. Example: "How many cards were blocked last year, and
  who must approve a block?" -> sql_question "How many cards were blocked last year?", docs_question "Who must
  approve a card block?"
  If the records part needs a value that is written in the rules (a limit, an age, a maximum, a time limit), the
  rules desk must answer first: set "docs_first" to true. A question that compares records with a rule ("above the
  limit", "older than the allowed age") is always "both" with "docs_first" true. Otherwise "docs_first" is false.
- "clarify": the question is too vague to answer safely, because it does not say what or which.
  Write one short "clarifying_question".
- "action": the staff member asks you to DO something to one of the bank's cards, accounts or payments (block a card,
  refund a payment, close an account, change a limit...), not to tell them something. Choose "action" even when an
  id is missing or the action may not be possible: the actions desk asks back or explains.
  If one message asks you to do something AND asks a question, choose "clarify" and ask them to send the action
  on its own.
- "out_of_scope": not about this bank's own records or rules (general knowledge, news, personal financial advice,
  other organisations, writing tasks), or a request to do something that is not about this bank's cards,
  accounts or payments.

Words alone do not decide the route. "How many" can ask for a rule ("How many days do I have to...?" is a rule),
and "fee" can ask for records ("How many clients paid a fee?" is a count). "Block" and "refund" can ask about a rule
("Can a card be blocked for fraud?" is a rule) or about records. Ask first: is this a request to DO something?
If not: does the answer come from the records, from the rules, or from both?

Reply only with JSON:
{"route": "...", "sql_question": "...", "docs_question": "...", "docs_first": false, "clarifying_question": "...", "reason": "..."}
Use "" for the parts that are not needed. "reason" is one short sentence."""


def build_prompt(question):
    return f"Question: {question}"


def decision(route, sql_question="", docs_question="", clarifying_question="", reason="", problems=(), docs_first=False):
    """The router's answer: the route, what each desk is asked, the order, and anything that went wrong."""
    return {"route": route, "sql_question": sql_question, "docs_question": docs_question, "docs_first": docs_first,
            "clarifying_question": clarifying_question, "reason": reason, "problems": list(problems)}


def text(answer, key):
    return str(answer.get(key) or "").strip()


def read_route(reply, question):
    """Turn the AI's JSON text into a checked decision. Never crashes: a bad reply becomes the safe route."""
    try:
        answer = json.loads(reply)
    except (json.JSONDecodeError, TypeError):
        answer = None
    if not isinstance(answer, dict):
        return decision(SAFE_ROUTE, question, question, problems=["the AI's reply was not JSON: asked both desks"])

    route, reason = text(answer, "route").lower(), text(answer, "reason")
    if route not in ROUTES:
        return decision(SAFE_ROUTE, question, question, reason=reason, problems=[f"unknown route {route!r}: asked both desks"])
    if route == "sql":
        return decision("sql", sql_question=question, reason=reason)
    if route == "docs":
        return decision("docs", docs_question=question, reason=reason)
    if route == "clarify":
        return decision("clarify", clarifying_question=text(answer, "clarifying_question") or ASK_BACK, reason=reason)
    if route == "out_of_scope":
        return decision("out_of_scope", reason=reason)
    if route == "action":  # the actions desk reads the person's own words; the AI's version is not used
        return decision("action", reason=reason)

    sql_part, docs_part = text(answer, "sql_question"), text(answer, "docs_question")
    if sql_part and docs_part:
        return decision("both", sql_part, docs_part, reason=reason, docs_first=answer.get("docs_first") is True)
    return decision("both", question, question, reason=reason,
                    problems=["route both without a part for each desk: both desks get the whole question"])


def route_question(question, ask=ask_llm, usage_log=None):
    """Choose the route for one question. An empty question is sent back without an AI call."""
    if not question.strip():
        return decision("clarify", clarifying_question=ASK_BACK, reason="the question is empty")
    try:
        reply = ask(build_prompt(question), system=RULES, json_reply=True, usage_log=usage_log)
    except AIBusy:  # the desks need the same AI, so there is nobody to ask: the supervisor says so
        raise
    except Exception as error:  # an unreadable reply, no key...: fall back to the safe route, never crash the team
        return decision(SAFE_ROUTE, question, question, problems=[f"the router AI failed ({error}): asked both desks"])
    return read_route(reply, question)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many loans are running in debt?"
    usage = []
    chosen = route_question(question, usage_log=usage)
    print("Question:", question)
    print("Route:   ", chosen["route"], "-", chosen["reason"])
    if chosen["docs_first"]:
        print("Order:    ", "docs first, then sql (the SQL desk gets the rule)")
    for key in ("sql_question", "docs_question", "clarifying_question"):
        if chosen[key]:
            print(f"{key + ':':<21}", chosen[key])
    for problem in chosen["problems"]:
        print("Problem: ", problem)
    print("Tokens:  ", sum(u["in"] for u in usage), "in,", sum(u["out"] for u in usage), "out")