"""The trace as a web page: how long each desk worked, how much AI it used, and what that costs.

The page only reads the guard's notebook in the visitor's practice bank. It never changes anything and never calls the AI.

It is one page of the website. Run the website:  python -m streamlit run streamlit_app.py
"""

import streamlit as st

from src.team.trace import FOOTNOTE, all_cases, by_desk, priced, steps_of

LIME = "#B8F34A"
COLUMNS = {
    "desk": "Desk",
    "seconds": st.column_config.NumberColumn("Seconds", format="%.1f"),
    "ai_calls": "AI calls",
    "tokens_in": st.column_config.NumberColumn("Tokens in", format="localized"),
    "tokens_out": st.column_config.NumberColumn("Tokens out", format="localized"),
    "paise": st.column_config.NumberColumn("Paise", format="%.1f"),
    "what_happened": st.column_config.TextColumn("What happened", width="large"),
}


def average(rows, name):
    return sum(row[name] for row in rows) / len(rows)


notebook = st.session_state["bank"].trace

st.set_page_config(layout="wide")  # this page needs more room than the others
st.title("Trace")
st.caption("Which desk worked on your questions, how long it took, and how much AI it used.")

cases = priced(all_cases(notebook))
if not cases:
    st.info("No trace yet. Ask a question on the Ask page first.")
    st.stop()

left, middle, right = st.columns(3)
left.metric("Cases", len(cases))
middle.metric("Average work time", f"{average(cases, 'seconds'):.1f} s")
right.metric("Average cost", f"{average(cases, 'paise'):.1f} paise")

st.header("Where the time and the money go")
desks = priced(by_desk(notebook))
left, right = st.columns(2)
for column, name, title in [(left, "seconds", "Average seconds for one job"), (right, "paise", "Average paise for one job")]:
    column.subheader(title)
    column.bar_chart(desks, x="desk", y=name, x_label="", y_label="", color=LIME, horizontal=True, sort=f"-{name}", height=280)

st.header("One case")
words = {case["case_id"]: f"{case['started_at']} · {case['question']}" for case in cases}
chosen = st.selectbox("Choose a case (the newest is on top)", list(words), format_func=words.get)
st.dataframe(priced(steps_of(chosen, notebook)), column_order=list(COLUMNS), column_config=COLUMNS, hide_index=True)
st.caption(FOOTNOTE)
