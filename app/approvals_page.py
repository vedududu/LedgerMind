"""The approvals page: say yes or no to the actions that wait for a person, and read the log of every decision.

The page only shows things and passes on clicks. The visitor's own practice bank does the work.

It is one page of the website. Run the website:  python -m streamlit run streamlit_app.py
"""

import streamlit as st

from src.team.supervisor import WAITING

BOXES = {"done": st.success, "rejected": st.info, WAITING: st.info}  # any other status: a warning
LOG_COLUMNS = {"decided_at": "Time", "case_id": "Case", "action": "Action", "decision": "Decision",
               "staff_name": "Staff", "staff_reason": "Reason"}


def show(final):
    """The result of a decision, in a coloured box."""
    BOXES.get(final["status"], st.warning)(final["answer"])
    for problem in final["problems"]:
        st.warning(problem)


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
        answer = {"decision": word, "staff_name": staff_name, "reason": reason}
        st.session_state["decided"] = bank.answer(case_id, answer)["final"]
        st.rerun()  # start the page again, so the lists are up to date


bank = st.session_state["bank"]

st.html('<style>[data-testid="stBaseButton-primaryFormSubmit"] * {color: #10130d}</style>')  # dark words on the lime button
st.title("Approvals")
st.caption("The AI proposes, the bank's rules check, and a person decides. Here, that person is you. "
           "This bank is yours alone: nothing you do here reaches another visitor.")

if "decided" in st.session_state:
    show(st.session_state.pop("decided"))

cases = bank.waiting()
st.header(f"Waiting for a decision ({len(cases)})")
if not cases:
    st.write("Nothing is waiting. On the Ask page, try: Block card 100, the client says it was stolen.")
for case in cases:
    case_form(case)

st.header("Decision log")
decisions = bank.decisions()
if decisions:
    st.dataframe(decisions, column_order=list(LOG_COLUMNS), column_config=LOG_COLUMNS, hide_index=True)
else:
    st.write("No decisions yet.")
