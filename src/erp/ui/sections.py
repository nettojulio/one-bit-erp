"""Navegação por tarefa e seleção explícita, sem acesso a dados."""

import streamlit as st


def focus_key(key):
    return f"_{key}_focus"


def clear_selection(key):
    st.session_state.pop(focus_key(key),None)
    st.session_state[key] = None


def select_record(key):
    st.session_state[focus_key(key)] = st.session_state.get(key)


def record_picker(options, *, key, label, format_func):
    """Consulta não escolhe o primeiro registro; detalhes mantêm um caminho de volta."""
    focused = st.session_state.get(focus_key(key))
    if focused not in options:
        clear_selection(key)
        focused = None
    if focused is not None:
        st.button("Voltar à consulta",key=f"{key}_back",icon=":material/arrow_back:",
                  on_click=clear_selection,args=(key,))
        st.session_state[key] = focused
    else:
        st.session_state[key] = None
    st.selectbox(label,options,index=None,placeholder={"Consultar cadastro":"Selecione o cadastro para consultar…","Consultar título":"Selecione um título…","Consultar ordem":"Selecione uma ordem de montagem…","Consultar compra":"Selecione uma compra…"}.get(label,"Selecione uma opção…"),key=key,
                 format_func=format_func,on_change=select_record,args=(key,),persist_state="session")
    return focused


def task_menu(label,options,*,key,selection_key=None):
    return st.pills(label,options,default=None if key in st.session_state else options[0],
                    required=True,key=key,label_visibility="collapsed",persist_state="session",
                    on_change=clear_selection if selection_key else "rerun",
                    args=(selection_key,) if selection_key else None)
