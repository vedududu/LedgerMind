"""The docs agent's answer writer: reads the policy sections the search found and answers ONLY from them.

    question + up to 5 policy chunks -> the AI (one Groq call, JSON reply) -> {covered, answer, used_ids, ...}

The AI is asked to follow the rules, and the code checks the reply anyway:
  - a citation to a section we did not give is removed (the AI cannot invent a source)
  - "covered" counts only if it is a real true AND at least one given section is cited

Run it:  python -m src.docs_agent.answer_writer "How much is the statement fee for weekly statements?"   (1 Groq call)
"""

import json
import sys

from src.llm import ask_llm

RULES = """You answer questions from employees of LedgerMind Demo Bank, using ONLY the policy sections given to you.

Rules:
1. Use only facts that are written in the sections. Never add outside knowledge and never guess.
2. If the sections do not answer the question, set "covered" to false, even if they talk about a similar topic
   (for example, a question about demat accounts is NOT answered by a section about bank accounts).
3. If "covered" is true, list in "used_ids" the id of every section your answer comes from, exactly as written in [brackets].
4. Write 1 to 3 short sentences in plain English. Copy numbers, amounts and time limits exactly as written.
5. If "covered" is false, "answer" says in one sentence that the policies do not cover the question.

Reply only with JSON: {"covered": true or false, "answer": "...", "used_ids": ["..."]}"""

NOT_SUPPORTED = "I could not find a policy section that clearly answers this question."


def build_prompt(question, chunks):
    """The question plus every section, each labelled with its id so the AI can cite it."""
    sections = "\n\n".join(f"[{chunk['id']}]\n{chunk['text']}" for chunk in chunks)
    return f"Question: {question}\n\nPolicy sections:\n\n{sections}"


def read_answer(reply, given_ids):
    """Turn the AI's JSON text into a checked dict, or stop with a clear error."""
    try:
        answer = json.loads(reply)
    except json.JSONDecodeError:
        raise ValueError(f"The AI's reply is not JSON: {reply[:200]}")
    if not isinstance(answer, dict) or "covered" not in answer or "answer" not in answer:
        raise ValueError(f"The AI's reply is missing 'covered' or 'answer': {reply[:200]}")

    cited = answer.get("used_ids") or []
    if isinstance(cited, str):
        cited = [cited]  # one id sent as plain text instead of a list
    cited = [str(section_id).strip() for section_id in cited]
    used_ids = [section_id for section_id in cited if section_id in given_ids]
    invented_ids = [section_id for section_id in cited if section_id not in given_ids]
    text = str(answer["answer"]).strip()
    problems = [f"cited a section that was not given: {section_id}" for section_id in invented_ids]

    covered = answer["covered"] is True  # only a real JSON true counts; "yes" or "true" (text) do not
    if covered and not used_ids:
        covered, text = False, NOT_SUPPORTED
        problems.append("said covered but cited none of the given sections")
    if not covered:
        used_ids = []  # an answer that is not covered has no sources
    return {"covered": covered, "answer": text, "used_ids": used_ids, "invented_ids": invented_ids, "problems": problems}


def write_policy_answer(question, chunks, ask=ask_llm, usage_log=None):
    """Ask the AI to answer from the chunks only. No chunks -> no AI call."""
    if not chunks:
        return {"covered": False, "answer": NOT_SUPPORTED, "used_ids": [], "invented_ids": [], "problems": []}
    reply = ask(build_prompt(question, chunks), system=RULES, json_reply=True, usage_log=usage_log)
    return read_answer(reply, [chunk["id"] for chunk in chunks])


if __name__ == "__main__":
    from src.docs_agent.search import search_policies

    question = " ".join(sys.argv[1:]) or "How much is the statement fee for weekly statements?"
    found = search_policies(question)
    usage = []
    written = write_policy_answer(question, found["chunks"], usage_log=usage)
    names = {chunk["id"]: f"{chunk['title']} > {chunk['section']}" for chunk in found["chunks"]}
    print("Question:", question)
    print(f"Search:   best score {found['best_score']}, passed the gate: {found['found']}")
    print("Covered: ", written["covered"])
    print("Answer:  ", written["answer"])
    for section_id in written["used_ids"]:
        print("Source:  ", names[section_id], f"[{section_id}]")
    for problem in written["problems"]:
        print("Problem: ", problem)
    print("Tokens:  ", sum(u["in"] for u in usage), "in,", sum(u["out"] for u in usage), "out")