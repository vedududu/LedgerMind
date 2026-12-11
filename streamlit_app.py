"""The LedgerMind website: the front door. Every visitor gets their own practice bank here.

Run it:  python -m streamlit run streamlit_app.py --server.address localhost
"""

import streamlit as st

from src.product.get_ready import get_ready
from src.product.practice_bank import PracticeBank

st.set_page_config(page_title="LedgerMind", layout="centered")


@st.cache_resource(show_spinner="Opening the bank. The first time takes about a minute...")
def open_the_bank():
    get_ready()  # only the very first visitor waits for this


open_the_bank()

if "bank" not in st.session_state:  # a new visitor
    st.session_state["bank"] = PracticeBank()

st.navigation([
    st.Page("app/chat_page.py", title="Ask", default=True),
    st.Page("app/approvals_page.py", title="Approvals"),
    st.Page("app/trace_page.py", title="Trace"),
]).run()
