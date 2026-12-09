"""Formulário de produtos e seleção de categoria."""

from decimal import Decimal

import streamlit as st

from erp.ui.catalog import render_catalog


def render(service,categories,identity):
    rows = categories.list(identity,active_only=True)

    def fields(current):
        options = {row["id"]:row for row in rows if row["active"] or row["id"] == current.get("category_id")}
        category_id = current.get("category_id")
        if category_id is not None and category_id not in options:
            options[category_id] = categories.get(identity,category_id)
        ids = list(options)
        data = dict(
            sku=st.text_input("SKU",value=current.get("sku", ""),max_chars=80,key=current["_ui_key"]+"_sku",persist_state="session"),
            category_id=st.selectbox("Categoria",ids,index=ids.index(current["category_id"]) if current.get("category_id") in ids else None,
                                    format_func=lambda value:options[value]["name"]+(" (inativa)" if not options[value]["active"] else ""),placeholder="Selecione uma categoria",key=current["_ui_key"]+"_category",persist_state="session"),
            sale_price=st.text_input("Preço de venda (R$)",value=str(current.get("sale_price",Decimal("0.00"))),key=current["_ui_key"]+"_price",persist_state="session"),
            minimum_stock=st.number_input("Estoque mínimo",min_value=0,max_value=2147483647,step=1,value=current.get("minimum_stock",0),key=current["_ui_key"]+"_minimum",persist_state="session"),
        )
        return data,bool(ids),None if ids else "Cadastre uma categoria ativa antes de criar produtos."

    render_catalog(service,identity,title="Produtos",fields=fields)
