"""The LedgerMind website: the front door. Every visitor gets their own practice bank here.

Run it:  python -m streamlit run streamlit_app.py --server.address localhost
"""

import streamlit as st

from app.look import HIRE_FLOAT, HIRE_POPUP, LEFT_PANEL, LOGO, MARK, STYLE
from src.product.get_ready import get_ready
from src.product.practice_bank import PracticeBank

st.set_page_config(page_title="LedgerMind", page_icon=MARK, layout="centered")
st.html(STYLE)
st.logo(LOGO, size="large")


@st.cache_resource(show_spinner="Opening the bank. The first time takes about a minute...")
def open_the_bank():
    get_ready()  # only the very first visitor waits for this


open_the_bank()

if "bank" not in st.session_state:  # a new visitor
    st.session_state["bank"] = PracticeBank()

approvals = st.Page("app/approvals_page.py", title="Approvals", icon=":material/verified_user:")
page = st.navigation([
    st.Page("app/chat_page.py", title="Ask", icon=":material/forum:", default=True),
    approvals,
    st.Page("app/trace_page.py", title="Trace", icon=":material/insights:"),
], position="top")

# The panels for recruiters, in the empty space left and right (the wide Trace page has no empty space).
# Drawn before the page, so they stay put while the office is working on an answer
if page.title != "Trace":
    st.markdown(LEFT_PANEL, unsafe_allow_html=True)
    st.markdown(HIRE_FLOAT, unsafe_allow_html=True)

page.run()

# After the page has done its work: is anything waiting for a yes? Then a button pops up that leads to it
waiting = len(st.session_state["bank"].waiting())
if waiting and page.title != "Approvals":
    with st.container(key="popup"):
        st.page_link(approvals, label=f"**{waiting}** waiting for your yes", icon=":material/notifications_active:")

if page.title == "Ask" and st.session_state.get("talk"):  # small screens: it pops up after the first answer
    st.markdown(HIRE_POPUP, unsafe_allow_html=True)
