"""Controles comuns; filtros novos reiniciam a página sem perder rascunhos."""
import streamlit as st

from erp.ui.sections import clear_selection


def requested_page(key, filters):
    signature = tuple(filters)
    if st.session_state.get(key+"_filters") != signature:
        st.session_state[key+"_filters"] = signature
        st.session_state[key+"_page"] = 1
    return st.session_state.get(key+"_page", 1)


def _move(key, page, selection_key):
    st.session_state[key+"_page"] = page
    if selection_key:
        clear_selection(selection_key)


def page_controls(result, *, key, selection_key=None):
    st.session_state[key+"_page"] = result["page"]
    start = (result["page"]-1)*result["page_size"]+1 if result["total"] else 0
    end = start+len(result["rows"])-1 if result["rows"] else 0
    st.caption(f"{start}–{end} de {result['total']} registros · Página {result['page']} de {result['pages']}")
    previous, following = st.columns(2)
    previous.button("Anterior", key=key+"_previous", disabled=result["page"] <= 1,
                    on_click=_move, args=(key,result["page"]-1,selection_key))
    following.button("Próxima", key=key+"_next", disabled=result["page"] >= result["pages"],
                     on_click=_move, args=(key,result["page"]+1,selection_key))
