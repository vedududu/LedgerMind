"""The approval desk as a web page: ask the team, then approve or reject the actions that wait for a person.

The page only shows things and passes on clicks. Every decision is made by the same code as in the terminal:
ask_supervisor() and answer_case() in src/team/supervisor.py.

Run it:  python -m streamlit run app/approvals_page.py
"""

from contextlib import closing

import pandas as pd
import streamlit as st

from src.actions.store import open_store
from src.team.supervisor import WAITING, answer_case, ask_supervisor, waiting_cases

BOXES = {"done": st.success, "answered": st.success, "rejected": st.info, WAITING: st.info}  # any other status: a warning


def show(final):
    """One answer from the team, in a coloured box."""
    BOXES.get(final["status"], st.warning)(final["answer"])
    for problem in final["problems"]:
        st.warning(problem)


def remember(final):
    """Keep the answer and start the page again, so the lists below are up to date."""
    st.session_state["final"] = final
    st.rerun()


def ask_form():
    with st.form("ask", clear_on_submit=True):
        question = st.text_input("Ask a question, or ask for a card block or a refund")
        if st.form_submit_button("Send", key="send") and question.strip():
            with st.spinner("The team is working..."):
                final = ask_supervisor(question)["final"]
            remember(final)


def case_form(case):
    """One waiting case: the proposal, and the person's decision."""
    case_id = case["case_id"]
    with st.form(case_id):
        st.subheader(case_id)
        st.text(f"Asked: {case['question']}")  # st.text shows the words exactly as they are: no links, no formatting
        st.text(f"Proposal: {case['message']}")
        for problem in case["problems"]:
            st.warning(problem)
        staff_name = st.text_input("Your name", key=f"name-{case_id}")
        reason = st.text_input("Reason", key=f"reason-{case_id}")
        left, right = st.columns(2)
        approved = left.form_submit_button("Approve", key=f"approve-{case_id}", type="primary", width="stretch")
        rejected = right.form_submit_button("Reject", key=f"reject-{case_id}", width="stretch")
    if approved or rejected:
        word = "approve" if approved else "reject"
        remember(answer_case(case_id, {"decision": word, "staff_name": staff_name, "reason": reason})["final"])


def decision_log():
    """Every decision so far, newest first."""
    with closing(open_store()) as store:
        return pd.read_sql_query("SELECT decided_at AS time, case_id, action, decision, staff_name AS staff, staff_reason AS reason "
                                 "FROM approval_log ORDER BY log_id DESC", store)


st.set_page_config(page_title="LedgerMind approvals", layout="centered")
st.html('<style>[data-testid="stBaseButton-primaryFormSubmit"] * {color: #10130d}</style>')  # dark words on the lime button
st.title("LedgerMind approval desk")
st.caption("The AI proposes, the bank's rules check, and a person decides. A pretend bank with made-up money.")

ask_form()
if "final" in st.session_state:
    show(st.session_state.pop("final"))

cases = waiting_cases()
st.header(f"Waiting for a decision ({len(cases)})")
if not cases:
    st.write("Nothing is waiting.")
for case in cases:
    case_form(case)

st.header("Decision log")
st.dataframe(decision_log(), hide_index=True)