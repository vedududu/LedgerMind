"""The LedgerMind website: the front door. Every visitor gets their own practice bank here.

Run it:  python -m streamlit run streamlit_app.py
"""

import streamlit as st

from src.product.practice_bank import PracticeBank

st.set_page_config(page_title="LedgerMind", layout="centered")

if "bank" not in st.session_state:  # a new visitor
    st.session_state["bank"] = PracticeBank()

st.navigation([st.Page("app/chat_page.py", title="Ask", default=True)]).run()