"""The reply slip: one standard shape for every worker's reply.

The supervisor (B3) reads only reply slips, never a worker's insides, so every worker must fill in
the same boxes, and a badly filled slip is refused at once instead of confusing the supervisor later.

Run it:  python -m src.team.reply
"""

from typing import TypedDict

AGENTS = ("sql", "docs")  # B4 adds "actions"
STATUSES = ("answered", "cannot_answer", "needs_clarification", "error")
CONFIDENCES = ("high", "medium", "low")


class Reply(TypedDict):
    agent: str          # who wrote the slip: "sql" or "docs"
    question: str       # the question it answers
    status: str         # answered / cannot_answer / needs_clarification / error
    answer: str         # a plain-English sentence, even when the answer is "I cannot answer this"
    confidence: str | None  # high / medium / low, only for answered slips
    sources: list[str]  # what the answer is based on: the SQL that ran, or policy sections
    details: dict       # extras for the trace screen (B5): the table, the chunks, the scores


class BadReplyError(ValueError):
    """A worker filled in its reply slip wrongly."""


def make_reply(agent, question, status, answer, confidence=None, sources=(), details=None) -> Reply:
    """Fill in a reply slip. Refuse a slip that breaks the rules."""
    if agent not in AGENTS:
        raise BadReplyError(f"unknown agent {agent!r}: must be one of {AGENTS}")
    if status not in STATUSES:
        raise BadReplyError(f"unknown status {status!r}: must be one of {STATUSES}")
    if not answer.strip():
        raise BadReplyError("every slip needs an answer sentence, even 'I cannot answer this'")
    if status == "answered":
        if confidence not in CONFIDENCES:
            raise BadReplyError(f"an answered slip needs a confidence from {CONFIDENCES}, not {confidence!r}")
        if not sources:
            raise BadReplyError("an answered slip must say what it is based on (sources)")
    elif confidence is not None:
        raise BadReplyError("only answered slips have a confidence")
    return Reply(
        agent=agent,
        question=question,
        status=status,
        answer=answer.strip(),
        confidence=confidence,
        sources=list(sources),
        details=details if details is not None else {},
    )


def reply_to_text(reply: Reply) -> str:
    """The slip as a few readable lines (for demos and the terminal)."""
    lines = [
        f"[{reply['agent']}] {reply['status']}" + (f" ({reply['confidence']} confidence)" if reply["confidence"] else ""),
        f"Q: {reply['question']}",
        f"A: {reply['answer']}",
    ]
    lines += [f"   source: {source}" for source in reply["sources"]]
    return "\n".join(lines)


if __name__ == "__main__":
    examples = [
        make_reply("sql", "How many loans does the bank have in total?", "answered",
                   "The bank has 682 loans in total.", "high",
                   ["SQL: SELECT COUNT(*) AS total_loans FROM loans;"]),
        make_reply("sql", "What is the email address of client 50?", "cannot_answer",
                   "The database does not store email addresses, so I cannot answer this."),
        make_reply("docs", "How much is the statement fee for weekly statements?", "answered",
                   "A weekly statement costs ₹30.00 per statement.", "high",
                   ["Fees and Charges Policy > Statement fees"]),
        make_reply("sql", "Who are our best clients?", "needs_clarification",
                   "What do you mean by 'best': the highest balance, the most transactions, or the largest loans?"),
    ]
    for slip in examples:
        print(reply_to_text(slip), end="\n\n")

    print("A badly filled slip is refused:")
    try:
        make_reply("docs", "Can a 15-year-old get a card?", "answered", "Yes.", "high")  # no sources!
    except BadReplyError as error:
        print("   BadReplyError:", error)