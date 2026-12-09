"""Compra com vários itens, recebimento e consultas integradas."""

from erp.core.formatting import format_datetime

import streamlit as st

from erp.core.formatting import format_decimal

from erp.ui.guidance import purchase_guidance, related_record
from erp.ui.tables import display_table, record_table
from erp.ui.pagination import requested_page, page_controls

from erp.core.validation import today
from erp.modules.purchases.rules import normalize_items
from erp.modules.purchases.service import PurchaseError
from erp.ui.session import key_for
from erp.ui.sections import task_menu,record_picker,focus_key,clear_selection
from erp.ui.design import page_heading,summary,form_panel,status_badge,primary_button


STATUS = {"DRAFT":"Rascunho","RECEIVED":"Recebida","CANCELLED":"Cancelada","OPEN":"Aberto","SETTLED":"Liquidado"}
ACTIONS = {"CREATED":"Compra registrada","RECEIVED":"Recebimento confirmado","CANCELLED":"Compra cancelada"}


def render_purchases(service, catalog, identity):
    page_heading("Compras","Do pedido ao recebimento: entrada de peças e contas a pagar integradas.")
    if created := st.session_state.pop("_purchase_created",None):
        st.session_state["purchase_view"] = "Consultar"
        st.session_state["purchase_selected"] = created
        st.session_state[focus_key("purchase_selected")] = created
    view = task_menu("Compras",["Consultar","Novo pedido de compra"],key="purchase_view",selection_key="purchase_selected")
    if message := st.session_state.pop("purchase_message",None):
        st.success(message)
    if view == "Novo pedido de compra":
        suppliers = {row["id"]:row for row in catalog.list(identity,"suppliers",active_only=True)}
        products = {row["id"]:row for row in catalog.list(identity,"products",active_only=True)}
        locations = {row["id"]:row for row in catalog.list(identity,"stock_locations",active_only=True)}
        with form_panel("purchase_new"):
            st.subheader("Novo pedido de compra")
            if suppliers and products and locations:
                _draft_form(service,identity,suppliers,products,locations)
            else:
                st.info("Cadastre pelo menos um fornecedor, um produto e um local de estoque ativos antes de comprar.")
        return
    focused = st.session_state.get(focus_key("purchase_selected"))
    if focused is None:
        search_column,status_column = st.columns([3,2])
        query = search_column.text_input("Buscar por fornecedor ou número da compra",key="purchase_search",persist_state="session").strip().casefold()
        status = status_column.selectbox("Situação",[None,"DRAFT","RECEIVED","CANCELLED"],format_func=lambda value:STATUS.get(value,"Todas"),key="purchase_status",persist_state="session",placeholder='Selecione uma opção…')
        result = service.page(identity,query,status,page=requested_page("purchase_results",(query,status)))
        rows = result["rows"]
        page_controls(result,key="purchase_results",selection_key="purchase_selected")
        summary([("Pedidos na consulta",result["total"]),("Aguardando recebimento",result["summary"]["DRAFT"]),("Recebidos",result["summary"]["RECEIVED"])])
        if not rows:
            st.info("Nenhuma compra corresponde à consulta. Abra Novo pedido de compra para criar um pedido.")
            return
        record_table([{"Compra":r["id"],"Fornecedor":r["supplier_name"],"Pedido":r["ordered_on"],"Vencimento":r["due_on"],"Total (R$)":r["total"],"Situação":STATUS[r["status"]]} for r in rows],record_ids=[r["id"] for r in rows],selection_key="purchase_selected",context=(query,status,result["page"]),hide_index=True,width="stretch")
        st.caption("Indicadores incluem todos os resultados dos filtros. Selecione uma compra para abrir detalhes e ações.")
    else:
        rows = service.page(identity,page=st.session_state.get("purchase_results_page",1))["rows"]
        if focused not in {row["id"] for row in rows}:
            rows.append(service.detail(identity,focused)["purchase"])
    lookup = {r["id"]:r for r in rows}
    selected = record_picker(list(lookup),key="purchase_selected",label="Consultar compra",format_func=lambda value:f"Compra #{value} · {lookup[value]['supplier_name']} · {STATUS[lookup[value]['status']]}")
    if selected is not None:
        with form_panel("purchase_detail"):
            _detail(service,identity,selected)


def _draft_form(service,identity,suppliers,products,locations):
    supplier = st.selectbox("Fornecedor",list(suppliers),format_func=lambda value:suppliers[value]["name"],key="purchase_supplier",persist_state="session",placeholder='Selecione um fornecedor…')
    ordered_column,due_column = st.columns(2)
    ordered = ordered_column.date_input("Data do pedido",format="DD/MM/YYYY",value=today(),max_value=today(),key="purchase_ordered",persist_state="session")
    due = due_column.date_input("Vencimento da conta a pagar",format="DD/MM/YYYY",value=today(),key="purchase_due",persist_state="session")
    lines = st.session_state.setdefault("purchase_lines",[])
    request_key = key_for("purchase_creation_key")
    with st.container(key="purchase_line_form"):
        product = st.selectbox("Produto",list(products),format_func=lambda value:f"{products[value]['sku']} — {products[value]['name']}",key="line_product",persist_state="session",placeholder='Selecione um produto…')
        location = st.selectbox("Local de entrada",list(locations),format_func=lambda value:locations[value]["name"],key="line_location",persist_state="session",placeholder='Selecione um local de entrada…')
        quantity_column,cost_column = st.columns(2)
        quantity = quantity_column.number_input("Quantidade",min_value=1,max_value=2147483647,value=1,step=1,key="line_quantity",persist_state="session")
        cost = cost_column.text_input("Custo unitário (R$)",value="0,00",key="line_cost",persist_state="session")
        add = st.button("Adicionar item",key="purchase_add_line")
    if add:
        try:
            candidate = normalize_items([*lines,dict(product_id=product,location_id=location,quantity=quantity,unit_cost=cost)])
        except PurchaseError as error:
            st.error(str(error))
        else:
            st.session_state["purchase_lines"] = lines = candidate
    if lines:
        display_table([
            {"Produto":products.get(item["product_id"],{}).get("name",f"Produto #{item['product_id']}"),
             "Local":locations.get(item["location_id"],{}).get("name",f"Local #{item['location_id']}"),
             "Quantidade":item["quantity"],"Custo (R$)":item["unit_cost"],
             "Subtotal (R$)":item["quantity"]*item["unit_cost"]} for item in lines
        ],hide_index=True,width="stretch")
        st.write(f"Total do pedido: R$ {format_decimal(sum(item['quantity']*item['unit_cost'] for item in lines))}")
        if st.button("Remover último item",key="purchase_remove_line"):
            st.session_state["purchase_lines"] = lines[:-1]
            st.rerun()
    if st.button("Limpar rascunho não registrado",key="purchase_clear_draft"):
        st.session_state["purchase_lines"] = []
        st.session_state.pop("purchase_creation_key",None)
        st.rerun()
    if primary_button("Registrar pedido",skin_key="purchase_save",disabled=not lines,key="purchase_save_draft",icon=":material/check:"):
        try:
            purchase = service.create(identity,supplier,ordered,due,lines,request_key)
        except PurchaseError as error:
            st.error(str(error))
        else:
            st.session_state["purchase_lines"] = []
            st.session_state.pop("purchase_creation_key",None)
            st.session_state["_purchase_created"] = purchase["id"]
            st.session_state["purchase_message"] = f"Compra #{purchase['id']} registrada. Estoque e financeiro ainda não foram alterados."
            st.rerun()


def _detail(service,identity,purchase_id):
    detail = service.detail(identity,purchase_id)
    purchase = detail["purchase"]
    status_badge(STATUS[purchase["status"]],"success" if purchase["status"] == "RECEIVED" else "neutral")
    st.info(purchase_guidance(purchase,detail["title"]))
    st.subheader(f"Compra #{purchase_id} · {STATUS[purchase['status']]}")
    display_table([
        {"SKU":item["product_sku"],"Produto":item["product_name"],"Local":item["location_name"],
         "Quantidade":item["quantity"],"Custo (R$)":item["unit_cost"],"Subtotal (R$)":item["line_total"]}
        for item in detail["items"]
    ],hide_index=True,width="stretch")
    if purchase["status"] == "DRAFT":
        with st.form(f"receive_{purchase_id}"):
            received_on = st.date_input("Data do recebimento",format="DD/MM/YYYY",value=today(),min_value=purchase["ordered_on"],max_value=today(),key=f"received_on_{purchase_id}")
            confirmed = st.checkbox("Confirmo o recebimento integral de todos os itens",key=f"receipt_confirm_{purchase_id}")
            submitted = st.form_submit_button("Confirmar recebimento",key=f"receipt_submit_{purchase_id}")
        if submitted:
            if not confirmed:
                st.error("Confirme a conferência dos itens antes de receber a compra.")
            else:
                try:
                    service.receive(identity,purchase_id,received_on,key_for(f"receipt_key_{purchase_id}"))
                except PurchaseError as error:
                    st.error(str(error))
                else:
                    st.session_state["purchase_message"] = "Recebimento confirmado: estoque atualizado e conta a pagar criada."
                    st.rerun()
    if title := detail["title"]:
        st.write(f"Conta a pagar #{title['id']}: R$ {format_decimal(title['amount'])} · vence {title['due_on']:%d/%m/%Y} · {STATUS[title['status']]}")
        related_record("Abrir conta a pagar",module="Contas a pagar",record_id=title["id"],
                       selection_key="finance_title_PAYABLE",view_key="finance_view_PAYABLE",view="Consultar títulos",key="purchases_open_title")
    if purchase["status"] != "CANCELLED":
        with st.expander("Cancelar compra"):
            st.caption("O cancelamento preserva o histórico e exige título aberto e estoque disponível suficiente quando a compra já foi recebida.")
            reason = st.text_area("Justificativa",max_chars=500,key=f"cancel_reason_{purchase_id}")
            confirmed = st.checkbox("Confirmo o cancelamento e a reversão dos efeitos aplicáveis",key=f"cancel_confirm_{purchase_id}")
            if st.button("Cancelar compra",disabled=not confirmed,key=f"cancel_submit_{purchase_id}"):
                try:
                    service.cancel(identity,purchase_id,reason,key_for(f"cancel_key_{purchase_id}"))
                except PurchaseError as error:
                    st.error(str(error))
                else:
                    st.session_state["purchase_message"] = "Compra cancelada. Histórico preservado e efeitos revertidos quando aplicável."
                    st.rerun()
    st.subheader("Histórico da compra")
    display_table([
        {"Evento":ACTIONS[event["action"]],"Data de negócio":event["business_on"],
         "Registrado em (Fortaleza)":format_datetime(event["occurred_at"]),
         "Autor (ID)":event["actor_id"],"Justificativa":event["reason"] or ""}
        for event in detail["events"]
    ],hide_index=True,width="stretch")
