"""The actions desk: the AI turns a staff request into a PROPOSED action. Nothing is done here.

The AI is offered two tools (forms it may fill in): block_card and refund_disputed_charge.
It either fills in one form, or replies in words (an id is missing, or no allowed reason fits).
Then plain code takes over:
    - only a known tool, with its fields as a JSON object, is accepted; extra fields are ignored
    - the policy rules (src/actions/rules.py) check the filled-in form against the database
    - the result is a proposal: ready for a person to approve, not allowed (and why), or no action
Running an approved action is a later step (4.6), always after a person says yes.

Run it:  python -m src.actions.actions_desk "Block card 380, the client says it was stolen."
"""

import json
import sys

from src.actions.rules import BLOCK_REASONS, check_block, check_refund
from src.llm import ask_llm_tool

TOOLS = [
    {"type": "function", "function": {
        "name": "block_card",
        "description": "Propose blocking one card. Nothing happens until a member of staff approves it.",
        "parameters": {"type": "object", "properties": {
            "card_id": {"type": "integer", "description": "the card's id number, exactly as the staff member gave it"},
            "reason_code": {"type": "string", "enum": list(BLOCK_REASONS),
                            "description": "the policy reason: " + "; ".join(f"{code} = {text}" for code, text in BLOCK_REASONS.items())},
            "note": {"type": "string", "description": "a short note in the staff member's words"},
        }, "required": ["card_id", "reason_code"]},
    }},
    {"type": "function", "function": {
        "name": "refund_disputed_charge",
        "description": "Propose refunding one disputed card payment. Nothing happens until a member of staff approves it.",
        "parameters": {"type": "object", "properties": {
            "transaction_id": {"type": "integer", "description": "the card payment's transaction id, exactly as given"},
            "amount": {"type": "number", "description": "the amount in rupees, exactly as the staff member gave it"},
            "reason": {"type": "string", "description": "why the refund is suggested, in the staff member's words"},
        }, "required": ["transaction_id", "amount", "reason"]},
    }},
]
FIELDS = {"block_card": ("card_id", "reason_code", "note"), "refund_disputed_charge": ("transaction_id", "amount", "reason")}

RULES = """You prepare actions for staff of LedgerMind Demo Bank. You can only PROPOSE an action by using a tool;
a member of staff must approve every action before anything happens.

- Use a tool only when the staff member clearly asks to block a card or to refund a disputed card payment.
- Use only the ids and amounts the staff member wrote. Never guess or invent an id or an amount.
- If the card id, the transaction id or the refund amount is missing, do not use a tool: ask for it in one short question.
- Pick the block reason that matches what the staff member said. If none of the four policy reasons fits
  (for example the account is overdrawn or a loan payment is late), do not use a tool: say in one short
  sentence that the policy does not allow a block for that reason.
- One action per request. If several are asked for, do not use a tool: ask for them one at a time."""

NOTHING_ASKED = "Please say which card to block or which disputed card payment to refund."


def proposal(request, status, message, action=None, arguments=None, check=None, problems=()):
    """One proposal: what was asked, what the AI filled in, what the rule check said."""
    return {"request": request, "status": status, "message": message, "action": action,
            "arguments": arguments or {}, "check": check, "problems": list(problems)}


def describe(checked):
    """The proposal in one plain sentence, from the checked facts (not from the AI's words)."""
    facts, asked = checked["facts"], checked["proposal"]
    if checked["action"] == "block_card":
        return f"Block card {asked['card_id']} ({facts['card_type']} card of account {facts['account_id']}): {facts['reason']}."
    return (f"Refund ₹{asked['amount']:,.2f} for card payment {asked['transaction_id']} of {facts['paid_on']} "
            f"into account {facts['refund_to_account']} (dispute {facts['dispute_id']}).")


def propose_action(request, ask=ask_llm_tool, block=check_block, refund=check_refund, usage_log=None):
    """Turn a staff request into a checked proposal. Never runs an action and never crashes."""
    if not request.strip():
        return proposal(request, "no_action", NOTHING_ASKED)
    try:
        reply = ask(request, TOOLS, system=RULES, usage_log=usage_log)
    except Exception as error:  # Groq down, timeout...
        return proposal(request, "error", f"The AI could not be reached: {error}")

    calls = reply["calls"]
    if not calls:  # the AI answered in words: something is missing or not allowed
        return proposal(request, "no_action", reply["text"].strip() or NOTHING_ASKED)
    if len(calls) > 1:
        return proposal(request, "no_action", "One action at a time, please: ask for each card block or refund separately.",
                        problems=[f"the AI filled in {len(calls)} forms at once"])

    action, raw = calls[0]
    if action not in FIELDS:
        return proposal(request, "error", f"The AI chose an unknown tool {action!r}.", problems=[f"unknown tool {action!r}"])
    try:
        filled = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        filled = None
    if not isinstance(filled, dict):
        return proposal(request, "error", "The AI's form could not be read.", action, problems=["the tool fields were not a JSON object"])

    problems = [f"ignored a field the AI added: {name!r}" for name in filled if name not in FIELDS[action]]
    arguments = {name: filled.get(name) for name in FIELDS[action]}
    if action == "block_card":
        checked = block(arguments["card_id"], arguments["reason_code"], arguments["note"] or "")
    else:
        checked = refund(arguments["transaction_id"], arguments["amount"], arguments["reason"] or "")

    if checked["allowed"]:
        return proposal(request, "ready_for_approval", describe(checked) + " A member of staff must approve it.",
                        action, arguments, checked, problems)
    return proposal(request, "not_allowed", "Not allowed: " + "; ".join(checked["problems"]) + ".",
                    action, arguments, checked, problems)


if __name__ == "__main__":
    usage = []
    found = propose_action(" ".join(sys.argv[1:]) or "Block card 380, the client says it was stolen.", usage_log=usage)
    print("Request:  ", found["request"])
    print("Status:   ", found["status"])
    print("AI filled:", found["action"], found["arguments"])
    print("Message:  ", found["message"])
    for problem in found["problems"]:
        print("Problem:  ", problem)
    print("Tokens:   ", sum(u["in"] for u in usage), "in,", sum(u["out"] for u in usage), "out")