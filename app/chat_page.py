"""The chat page: ask the bank's office a question and read the answer.

It is one page of the website. Run the website:  python -m streamlit run streamlit_app.py
"""

from datetime import date

import streamlit as st

from src.team.supervisor import WAITING

EXAMPLES = [
    "How many gold cards are there?",
    "How long do I have to dispute a card payment?",
    "Block card 100, the client says it was stolen.",
]
DESKS = {"sql": "records desk", "docs": "policies desk", "actions": "actions desk"}
SORRY = "Something went wrong on our side. The AI may be busy: please wait a minute and try again."

# The free AI allows about 50 questions a day for the whole website, so nobody may use them all up
VISITOR_LIMIT = 10
DAILY_LIMIT = 40
LONGEST_QUESTION = 500  # letters


def details(case):
    """The small grey line under an answer: who worked on it, and how sure the office is."""
    parts = ["Asked: " + " and ".join(DESKS[desk] for desk in case["visited"])] if case["visited"] else []
    if case["final"]["confidence"]:
        parts.append(f"Confidence: {case['final']['confidence']}")
    return " · ".join(parts)


def show_answer(case):
    final = case["final"]
    if final["status"] == "error":  # never show a stranger our raw error messages
        st.warning(SORRY)
        return
    st.text(final["answer"])  # st.text shows the AI's words exactly as they are: no links, no pictures
    if final["status"] == WAITING:
        if case["case_id"] in [waiting["case_id"] for waiting in bank.waiting()]:
            st.info("Nothing has been done yet. A person must say yes first. That is you: open the Approvals page.")
        else:
            st.info("You decided this one. The Approvals page shows what happened.")
    if details(case):
        st.caption(details(case))
    if final["sources"]:
        with st.expander("Where this answer comes from"):
            for source in final["sources"]:
                if source.startswith("SQL: "):
                    st.code(source.removeprefix("SQL: "), language="sql", wrap_lines=True)
                else:
                    st.text(source)


@st.cache_resource
def counter():
    """How many questions ALL visitors asked today. Every visitor gets this same counter."""
    return {"day": None, "questions": 0}


def limit_reached():
    """Count this question. If it is one too many, return the message to show instead."""
    today = counter()
    if today["day"] != date.today():
        today.update(day=date.today(), questions=0)
    if len(talk) >= VISITOR_LIMIT:
        return f"You have asked {VISITOR_LIMIT} questions, the limit for one visit. Thank you for trying LedgerMind!"
    if today["questions"] >= DAILY_LIMIT:
        return "LedgerMind has answered all its free questions for today. Please come back tomorrow."
    today["questions"] += 1
    return None


def pick(example):
    st.session_state["picked"] = example


bank = st.session_state["bank"]
talk = st.session_state.setdefault("talk", [])  # everything asked so far: (question, case)

st.title("LedgerMind")
st.caption("An AI office for a pretend bank. It looks up records, reads the bank's rules, and asks a person before it changes anything.")

question = st.chat_input("Ask about the bank", max_chars=LONGEST_QUESTION) or st.session_state.pop("picked", None)

if not talk and not question:
    st.write("Try one of these:")
    for example in EXAMPLES:
        st.button(example, on_click=pick, args=[example], width="stretch")

for old_question, case in talk:
    with st.chat_message("user"):
        st.text(old_question)
    with st.chat_message("assistant"):
        show_answer(case)

if question:
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        too_many = limit_reached()
        if too_many:
            st.warning(too_many)
        else:
            with st.spinner("The office is working. The first question can take up to a minute..."):
                case = bank.ask(question)
            show_answer(case)
            talk.append((question, case))
