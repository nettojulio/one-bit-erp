"""Tabelas formatadas sem substituir os dados numéricos ou cronológicos."""

from datetime import date, datetime

import pandas as pd
import streamlit as st

from erp.core.formatting import format_decimal, format_date, format_datetime


def display_table(data, **kwargs):
    frame = pd.DataFrame(data)
    formats = {}
    columns = dict(kwargs.pop("column_config", {}))
    for column in frame.columns:
        values = frame[column].dropna()
        if "(R$)" in str(column):
            formats[column] = format_decimal
        elif not values.empty:
            value = values.iloc[0]
            if isinstance(value, datetime):
                formats[column] = format_datetime
            elif isinstance(value, date):
                formats[column] = format_date
                columns.setdefault(column, st.column_config.DateColumn(format="DD/MM/YYYY"))
    return st.dataframe(frame.style.format(formats, na_rep=""), column_config=columns, **kwargs)


def open_table_record(table_key, record_ids, selection_key, detail_key=None):
    """Callback: só a linha selecionada nesta página pode abrir detalhes."""
    state = st.session_state.get(table_key, {})
    selected = state.get("selection", {}).get("rows", [])
    if len(selected) != 1 or type(selected[0]) is not int or not 0 <= selected[0] < len(record_ids):
        return
    record_id = record_ids[selected[0]]
    st.session_state[selection_key] = record_id
    st.session_state[detail_key or f"_{selection_key}_focus"] = record_id


def record_table(data, *, record_ids, selection_key, detail_key=None, context=(), **kwargs):
    """Identidade da grade inclui filtros/página para descartar seleções antigas."""
    from hashlib import sha256
    ids = tuple(record_ids)
    signature = sha256(repr((ids, context)).encode()).hexdigest()[:16]
    key = f"record_grid_{selection_key}_{signature}"
    st.caption("Clique em uma linha para abrir os detalhes ou use o seletor abaixo.")
    return display_table(data, key=key, selection_mode="single-row",
                         on_select=lambda: open_table_record(key, ids, selection_key, detail_key), **kwargs)
