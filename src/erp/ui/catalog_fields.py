"""Campos de formulário compartilhados entre cadastros com a mesma estrutura."""

import streamlit as st


def contact_fields(current):
    return dict(email=st.text_input("E-mail (opcional)",value=current.get("email") or "",max_chars=200,key=current["_ui_key"]+"_email",persist_state="session"),
                phone=st.text_input("Telefone (opcional)",value=current.get("phone") or "",max_chars=200,key=current["_ui_key"]+"_phone",persist_state="session")),True,None


def no_extra_fields(current):
    return {},True,None
