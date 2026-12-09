from uuid import uuid4

import streamlit as st


def key_for(name):
    if name not in st.session_state:
        st.session_state[name] = str(uuid4())
    return st.session_state[name]
