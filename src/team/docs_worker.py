"""The docs worker: search the policies, let the answer writer read them, and fill in a reply slip.

    question -> search_policies (B0) -> below the gate? "not covered", no AI call
             -> write_policy_answer (the AI reads the 5 sections) -> not covered? "not covered"
             -> answered slip with the cited sections as sources and a confidence

Run it:  python -m src.team.docs_worker "How long do I have to dispute a card payment?"   (1 Groq call)
"""

import sys

from src.docs_agent.answer_writer import write_policy_answer
from src.docs_agent.search import search_policies
from src.team.reply import Reply, make_reply, reply_to_text

NOT_IN_POLICIES = "The bank's policies do not cover this question."
SURE_SCORE = 0.0  # the reranker's middle point: above 0 it judges the section more likely relevant than not


def rate_confidence(best_cited_score, problems):
    """Two signals: how strongly the cited section matched the question, and whether the AI's reply needed fixing."""
    strong_match = best_cited_score >= SURE_SCORE
    clean_reply = not problems
    if strong_match and clean_reply:
        return "high"
    if strong_match or clean_reply:
        return "medium"
    return "low"


def docs_worker(question, search=search_policies, write=write_policy_answer, usage_log=None) -> Reply:
    """Answer from the policies and return a reply slip. `search` and `write` can be swapped for fakes in tests."""
    try:
        found = search(question)
    except Exception as error:  # index missing, model download failed...: report it, never crash the team
        return make_reply("docs", question, "error", f"The policy search failed: {error}")

    details = {
        "best_score": found["best_score"],
        "chunks": [{"id": c["id"], "section": f"{c['title']} > {c['section']}", "score": c["rerank_score"]} for c in found["chunks"]],
    }
    if not found["found"]:  # below the gate: nothing relevant, so do not spend an AI call
        return make_reply("docs", question, "cannot_answer", NOT_IN_POLICIES, details=details)

    try:
        written = write(question, found["chunks"], usage_log=usage_log)
    except Exception as error:  # Groq down, broken reply...
        return make_reply("docs", question, "error", f"The answer writer failed: {error}", details=details)

    details.update(used_ids=written["used_ids"], problems=written["problems"])
    if not written["covered"]:
        return make_reply("docs", question, "cannot_answer", written["answer"], details=details)

    by_id = {chunk["id"]: chunk for chunk in found["chunks"]}
    cited = [by_id[section_id] for section_id in written["used_ids"]]
    return make_reply(
        "docs", question, "answered", written["answer"],
        confidence=rate_confidence(max(chunk["rerank_score"] for chunk in cited), written["problems"]),
        sources=[f"{chunk['title']} > {chunk['section']}" for chunk in cited],
        details=details,
    )


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How long do I have to dispute a card payment?"
    print(reply_to_text(docs_worker(question)))