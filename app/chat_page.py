"""The chat page: ask the bank's office a question, watch the desks work, and read the answer.

It is one page of the website. Run the website:  python -m streamlit run streamlit_app.py --server.address localhost
"""

import time
from datetime import date

import streamlit as st

from app.look import MARK, office_map
from src.team.supervisor import WAITING

EXAMPLES = [  # icon, title, question
    (":material/database:", "Look up records", "How many gold cards are there?"),
    (":material/menu_book:", "Ask about the rules", "How long do I have to dispute a card payment?"),
    (":material/credit_card_off:", "Block a card", "Block card 100, the client says it was stolen."),
]
DESKS = {"sql": "records desk", "docs": "policies desk", "actions": "actions desk"}
SORRY = "Something went wrong on our side. The AI may be busy: please wait a minute and try again."

# The free AI allows about 50 questions a day for the whole website, so nobody may use them all up
VISITOR_LIMIT = 10
DAILY_LIMIT = 40
LONGEST_QUESTION = 500  # letters

# A new answer appears a few words at a time, like a chat app. It is already checked: this is only how it is shown
TYPING_UPDATES = 40     # at most this many redraws, however long the answer
TYPING_PAUSE = 0.05     # seconds between redraws: even a long answer is fully there in about 2 s
CURSOR = " ▌"


def details(case):
    """The small grey line under an answer: who worked on it, and how sure the office is."""
    parts = ["Asked: " + " and ".join(DESKS[desk] for desk in case["visited"])] if case["visited"] else []
    if case["final"]["confidence"]:
        parts.append(f"Confidence: {case['final']['confidence']}")
    return " · ".join(parts)


def still_waits(case):
    return case["case_id"] in [waiting["case_id"] for waiting in bank.waiting()]


def ending(case):
    """How the map of the office ends: done, failed, waiting for you, or decided by you."""
    status = case["final"]["status"]
    if status == WAITING:
        return "waiting" if still_waits(case) else "decided"
    return "failed" if status == "error" else "done"


def type_out(text):
    """Show the text a few words at a time. Still st.text, so links and pictures stay plain words."""
    box = st.empty()
    words = text.split(" ")
    step = max(1, -(-len(words) // TYPING_UPDATES))  # words per redraw, rounded up
    for end in range(step, len(words), step):
        box.text(" ".join(words[:end]) + CURSOR)
        time.sleep(TYPING_PAUSE)
    box.text(text)  # the last redraw is always the whole answer, exactly as the office wrote it


def show_answer(case, typing=False):
    final = case["final"]
    if final["status"] == "error":  # never show a stranger our raw error messages
        st.warning(SORRY)
        return
    if typing:
        type_out(final["answer"])
    else:
        st.text(final["answer"])  # st.text shows the AI's words exactly as they are: no links, no pictures
    if final["status"] == WAITING:
        if still_waits(case):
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


def ask_and_watch(question, place):
    """Ask the office, and redraw the map in its place every time a desk starts or finishes."""
    steps, started = {}, {}

    def on_step(desk, state):
        if state == "working":
            started[desk] = time.perf_counter()
        steps[desk] = (state, time.perf_counter() - started[desk])
        place.markdown(office_map(steps), unsafe_allow_html=True)

    place.markdown(office_map(steps), unsafe_allow_html=True)
    case = bank.ask(question, on_step)
    place.markdown(office_map(steps, ending(case)), unsafe_allow_html=True)
    return case, steps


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
talk = st.session_state.setdefault("talk", [])  # everything asked so far: (question, case, what every desk did)

question = st.chat_input("Ask about the bank", max_chars=LONGEST_QUESTION) or st.session_state.pop("picked", None)

if not talk and not question:
    with st.container(key="welcome"):
        st.html('<div class="hello">Welcome to LedgerMind Demo Bank</div>')
        st.title("What would you like to know today?", anchor=False)
        st.caption("An AI office for a pretend bank. It looks up records, reads the bank's rules, and asks you before it changes anything.")
        for column, (icon, title, example) in zip(st.columns(3), EXAMPLES):
            column.button(f"**{title}** {example}", icon=icon, on_click=pick, args=[example], width="stretch")

else:
    with st.container(key="map"):  # one map for the whole talk: it always shows the newest question
        place = st.empty()
    if talk:
        _, case, steps = talk[-1]
        place.markdown(office_map(steps, ending(case)), unsafe_allow_html=True)

for old_question, case, steps in talk:
    with st.chat_message("user"):
        st.text(old_question)
    with st.chat_message("assistant", avatar=MARK):
        show_answer(case)

if question:
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant", avatar=MARK):
        too_many = limit_reached()
        if too_many:
            st.warning(too_many)
        else:
            with st.spinner("The office is working. The first question can take up to a minute..."):
                case, steps = ask_and_watch(question, place)
            show_answer(case, typing=True)  # only the new answer types itself out; old ones are simply there
            talk.append((question, case, steps))
