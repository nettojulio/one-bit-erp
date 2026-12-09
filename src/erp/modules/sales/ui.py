"""Orçamentos, vendas, entrega, comprovante e títulos a receber."""

from erp.core.formatting import format_datetime

import streamlit as st

from erp.core.formatting import format_decimal

from erp.ui.guidance import sale_guidance, related_record
from erp.ui.tables import display_table, record_table
from erp.ui.pagination import requested_page, page_controls

from erp.core.validation import today
from erp.modules.sales.rules import normalize_sale_items,normalize_service_fee
from erp.modules.sales.service import SaleError
from erp.ui.session import key_for
from erp.ui.design import page_heading,summary,form_panel,status_badge,primary_button


STATUS = {"QUOTE":"Orçamento/pedido","CONFIRMED":"Confirmada","DELIVERED":"Entregue",
          "CANCELLED":"Cancelada","OPEN":"Aberto","SETTLED":"Liquidado"}
ACTIONS = {"CREATED":"Orçamento registrado","CONFIRMED":"Venda confirmada","DELIVERED":"Entrega registrada","CANCELLED":"Venda cancelada"}


QUOTE_FIELDS = {"sale_customer","sale_quoted","sale_due","sale_kind","sale_service_fee",
                "sale_line_product","sale_line_location","sale_line_quantity"}


def _remember_quote():
    st.session_state["_sale_draft"] = {
        key:value for key,value in st.session_state.items()
        if key in QUOTE_FIELDS or key.startswith("sale_line_price_")
    }


def _open_selected_sale():
    st.session_state["_sale_detail_id"] = st.session_state.get("sale_selected")


def _back_to_sales():
    st.session_state.pop("_sale_detail_id",None)
    st.session_state["sale_selected"] = None


def _change_sales_view():
    _back_to_sales()


def render_sales(service,catalog,identity):
    page_heading("Vendas","Orçamentos, confirmação e entrega com estoque e recebíveis conectados.")
    if created := st.session_state.pop("_sale_created",None):
        st.session_state["sale_view"] = "Consultar"
        st.session_state["sale_selected"] = created
        st.session_state["_sale_detail_id"] = created
    view = st.pills("Vendas",["Consultar","Novo orçamento/pedido"],
                    default=None if "sale_view" in st.session_state else "Consultar",
                    required=True,key="sale_view",on_change=_change_sales_view,label_visibility="collapsed")
    if message := st.session_state.pop("sale_message",None):
        st.success(message)
    if view == "Novo orçamento/pedido":
        if st.session_state.get("_sale_previous_view") != view:
            for key,value in st.session_state.get("_sale_draft",{}).items():
                st.session_state[key] = value
        st.session_state["_sale_previous_view"] = view
        customers = {row["id"]:row for row in catalog.list(identity,"customers",active_only=True)}
        products = {row["id"]:row for row in catalog.list(identity,"products",active_only=True)}
        locations = {row["id"]:row for row in catalog.list(identity,"stock_locations",active_only=True)}
        with form_panel("sale_new"):
            st.subheader("Novo orçamento/pedido")
            st.caption("Orçamentos não reservam estoque. Confirmar componentes baixa o estoque; confirmar montagem reserva as peças e gera o título.")
            if customers and products and locations:
                _quote_form(service,identity,customers,products,locations)
            else:
                st.info("Cadastre cliente, produto e local de estoque ativos antes de criar um orçamento.")
        return
    st.session_state["_sale_previous_view"] = view
    detail_id = st.session_state.get("_sale_detail_id")
    if detail_id is not None:
        st.button("Voltar à consulta",key="sale_back",icon=":material/arrow_back:",on_click=_back_to_sales)
        row = service.detail(identity,detail_id)["sale"]
        rows = service.page(identity,page=st.session_state.get("sale_results_page",1))["rows"]
        lookup = {item["id"]:item for item in rows}
        lookup[detail_id] = row
        options = list(lookup)
        if st.session_state.get("sale_selected") not in options:
            st.session_state["sale_selected"] = detail_id
        st.selectbox("Venda em consulta",options,key="sale_selected",on_change=_open_selected_sale,
                     format_func=lambda value:f"Venda #{value} · {lookup[value]['customer_name']} · {STATUS[lookup[value]['status']]}",placeholder='Selecione uma opção…')
        with form_panel("sale_detail"):
            _detail(service,identity,detail_id)
        return
    _consult_sales(service,identity)


def _consult_sales(service,identity):
    for key,value in st.session_state.get("_sale_filters",{}).items():
        if key not in st.session_state:
            st.session_state[key] = value
    search_column,status_column = st.columns([3,2])
    query = search_column.text_input("Buscar por cliente ou número da venda",key="sale_search").strip().casefold()
    statuses = {"ALL":"Todas","QUOTE":STATUS["QUOTE"],"CONFIRMED":STATUS["CONFIRMED"],
                "DELIVERED":STATUS["DELIVERED"],"CANCELLED":STATUS["CANCELLED"]}
    status = status_column.selectbox("Situação",list(statuses),key="sale_status_filter",format_func=statuses.get,placeholder='Selecione uma opção…')
    st.session_state["_sale_filters"] = {"sale_search":st.session_state["sale_search"],"sale_status_filter":status}
    result = service.page(identity,query,None if status == "ALL" else status,
                          page=requested_page("sale_results",(query,status)))
    filtered = result["rows"]
    page_controls(result,key="sale_results",selection_key="sale_selected")
    summary([("Vendas na consulta",result["total"]),("Orçamentos",result["summary"]["QUOTE"]),
             ("Entregues",result["summary"]["DELIVERED"])])
    if not filtered:
        st.info("Nenhuma venda encontrada com os filtros informados. Abra Novo orçamento/pedido para começar.")
        return
    record_table([
        {"Venda":row["id"],"Cliente":row["customer_name"],"Orçamento":row["quoted_on"],"Vencimento":row["due_on"],
         "Total (R$)":row["total"],"Situação":STATUS[row["status"]]} for row in filtered
    ],record_ids=[r["id"] for r in filtered],selection_key="sale_selected",context=(query,status,result["page"]),detail_key="_sale_detail_id",hide_index=True,width="stretch")
    st.caption("Indicadores incluem todos os resultados dos filtros. Selecione uma venda para consultar detalhes e ações.")
    lookup = {row["id"]:row for row in filtered}
    if st.session_state.get("sale_selected") not in lookup:
        st.session_state["sale_selected"] = None
    st.selectbox("Consultar venda",list(lookup),index=None,placeholder="Selecione uma venda…",
                 key="sale_selected",on_change=_open_selected_sale,
                 format_func=lambda value:f"Venda #{value} · {lookup[value]['customer_name']} · {STATUS[lookup[value]['status']]}")


def _quote_form(service,identity,customers,products,locations):
    customer = st.selectbox("Cliente",list(customers),format_func=lambda value:customers[value]["name"],key="sale_customer",placeholder='Selecione um cliente…')
    quoted_column,due_column = st.columns(2)
    quoted = quoted_column.date_input("Data do orçamento",format="DD/MM/YYYY",value=None if "sale_quoted" in st.session_state else today(),max_value=today(),key="sale_quoted")
    due = due_column.date_input("Vencimento da conta a receber",format="DD/MM/YYYY",value=None if "sale_due" in st.session_state else today(),key="sale_due")
    kind = st.selectbox("Tipo de venda",["COMPONENTS","ASSEMBLY"],format_func=lambda value:"Componentes" if value == "COMPONENTS" else "PC com montagem",key="sale_kind",placeholder='Selecione uma opção…')
    fee = st.text_input("Serviço de montagem (R$)",value=None if "sale_service_fee" in st.session_state else "100.00",key="sale_service_fee") if kind == "ASSEMBLY" else "0.00"
    lines = st.session_state.setdefault("sale_lines",[])
    request_key = key_for("sale_creation_key")
    product = st.selectbox("Produto",list(products),format_func=lambda value:f"{products[value]['sku']} — {products[value]['name']}",key="sale_line_product",placeholder='Selecione um produto…')
    with st.form("sale_line_form"):
        location = st.selectbox("Local de saída",list(locations),format_func=lambda value:locations[value]["name"],key="sale_line_location",placeholder='Selecione um local de saída…')
        quantity_column,price_column = st.columns(2)
        quantity = quantity_column.number_input("Quantidade",min_value=1,max_value=2147483647,value=None if "sale_line_quantity" in st.session_state else 1,step=1,key="sale_line_quantity")
        price_key = f"sale_line_price_{product}"
        price = price_column.text_input("Preço unitário (R$)",value=None if price_key in st.session_state else str(products[product]["sale_price"]),key=price_key)
        submitted = st.form_submit_button("Adicionar item",key="sale_add_line")
    if submitted:
        try:
            candidate = normalize_sale_items([*lines,dict(product_id=product,location_id=location,quantity=quantity,unit_price=price)])
        except SaleError as error:
            st.error(str(error))
        else:
            st.session_state["sale_lines"] = lines = candidate
    if lines:
        display_table([
            {"Produto":products.get(item["product_id"],{}).get("name",f"Produto #{item['product_id']}"),
             "Local":locations.get(item["location_id"],{}).get("name",f"Local #{item['location_id']}"),
             "Quantidade":item["quantity"],"Preço (R$)":item["unit_price"],
             "Subtotal (R$)":item["quantity"]*item["unit_price"]} for item in lines
        ],hide_index=True,width="stretch")
        st.write(f"Subtotal dos componentes: R$ {format_decimal(sum(item['quantity']*item['unit_price'] for item in lines))}")
        try:
            total = sum(item["quantity"]*item["unit_price"] for item in lines)+normalize_service_fee(kind,fee)
            st.write(f"Total com serviço: R$ {format_decimal(total)}")
        except SaleError as error:
            st.error(str(error))
        if st.button("Remover último item",key="sale_remove_line"):
            st.session_state["sale_lines"] = lines[:-1]
            st.rerun()
    _remember_quote()
    if st.button("Limpar orçamento não registrado",key="sale_clear_quote"):
        st.session_state["sale_lines"] = []
        st.session_state.pop("sale_creation_key",None)
        st.rerun()
    if primary_button("Registrar orçamento/pedido",skin_key="sale_save",disabled=not lines,key="sale_save_quote",icon=":material/check:"):
        try:
            sale = service.create(identity,customer,quoted,due,lines,request_key,kind=kind,service_fee=fee)
        except SaleError as error:
            st.error(str(error))
        else:
            st.session_state["sale_lines"] = []
            st.session_state.pop("sale_creation_key",None)
            st.session_state.pop("_sale_draft",None)
            st.session_state["_sale_created"] = sale["id"]
            st.session_state["sale_message"] = f"Orçamento #{sale['id']} registrado, sem reserva, baixa de estoque ou cobrança."
            st.rerun()


def _detail(service,identity,sale_id):
    detail = service.detail(identity,sale_id)
    sale = detail["sale"]
    status_badge(STATUS[sale["status"]],"success" if sale["status"] == "DELIVERED" else "neutral")
    st.info(sale_guidance(sale,detail["assembly"],detail["title"]))
    order = detail["assembly"]
    if order:
        related_record("Abrir ordem de montagem",module="Montagem",record_id=order["id"],selection_key="assembly_selected",
                       view_key="assembly_view",view="Consultar ordens",key="sale_open_assembly")
    if sale["kind"] == "ASSEMBLY":
        st.write(f"Serviço de montagem: R$ {format_decimal(sale['service_fee'])} · Total da venda: R$ {format_decimal(sale['total'])}")
        if order:
            from erp.modules.assembly.ui import STATUS as ASSEMBLY_STATUS
            st.write(f"Ordem de montagem #{order['id']}: {ASSEMBLY_STATUS[order['status']]}")
    st.subheader(f"Venda #{sale_id} · {STATUS[sale['status']]}")
    display_table([
        {"SKU":item["product_sku"],"Produto":item["product_name"],"Local":item["location_name"],
         "Quantidade":item["quantity"],"Preço (R$)":item["unit_price"],"Subtotal (R$)":item["line_total"]} for item in detail["items"]
    ],hide_index=True,width="stretch")
    if sale["status"] == "QUOTE":
        with st.form(f"confirm_sale_{sale_id}"):
            confirmed_on = st.date_input("Data da confirmação",format="DD/MM/YYYY",value=today(),min_value=sale["quoted_on"],max_value=today(),key=f"sale_confirmed_on_{sale_id}")
            consent = st.checkbox("Confirmo os itens, os valores e a reserva para montagem" if sale["kind"] == "ASSEMBLY" else "Confirmo os itens, os valores e a baixa de estoque",key=f"sale_confirm_consent_{sale_id}")
            submitted = st.form_submit_button("Confirmar venda",key=f"sale_confirm_submit_{sale_id}")
        if submitted:
            if not consent:
                st.error("Confira e confirme os itens e valores antes de concluir a venda.")
            else:
                try:
                    service.confirm(identity,sale_id,confirmed_on,key_for(f"sale_confirmation_key_{sale_id}"))
                except SaleError as error:
                    st.error(str(error))
                else:
                    st.session_state["sale_message"] = "Venda confirmada: conta a receber criada e peças reservadas para montagem." if sale["kind"] == "ASSEMBLY" else "Venda confirmada: estoque baixado e conta a receber criada."
                    st.rerun()
    if title := detail["title"]:
        st.write(f"Conta a receber #{title['id']}: R$ {format_decimal(title['amount'])} · vence {title['due_on']:%d/%m/%Y} · {STATUS[title['status']]}")
        related_record("Abrir conta a receber",module="Contas a receber",record_id=title["id"],
                       selection_key="finance_title_RECEIVABLE",view_key="finance_view_RECEIVABLE",view="Consultar títulos",key="sales_open_title")
    if sale["status"] == "CONFIRMED" and order and order["status"] != "COMPLETED":
        st.info("Conclua a ordem na área Montagem para liberar a entrega.")
    if sale["status"] == "CONFIRMED" and (not order or order["status"] == "COMPLETED"):
        with st.form(f"deliver_sale_{sale_id}"):
            delivered_on = st.date_input("Data da entrega",format="DD/MM/YYYY",value=today(),min_value=order["completed_on"] if order else sale["confirmed_on"],max_value=today(),key=f"sale_delivered_on_{sale_id}")
            consent = st.checkbox("Confirmo a entrega integral da venda",key=f"sale_delivery_consent_{sale_id}")
            submitted = st.form_submit_button("Registrar entrega",key=f"sale_delivery_submit_{sale_id}")
        if submitted:
            if not consent:
                st.error("Confirme a entrega dos componentes antes de registrar.")
            else:
                try:
                    service.deliver(identity,sale_id,delivered_on,key_for(f"sale_delivery_key_{sale_id}"))
                except SaleError as error:
                    st.error(str(error))
                else:
                    st.session_state["sale_message"] = "Entrega registrada, sem nova baixa ou cobrança."
                    st.rerun()
    if sale["status"] in {"QUOTE","CONFIRMED"}:
        with st.expander("Cancelar orçamento ou venda"):
            st.caption("Antes da entrega, o cancelamento de venda confirmada devolve os componentes ao estoque e exige título aberto.")
            returned = False
            if order and order["status"] in {"IN_PROGRESS","COMPLETED"}:
                returned = st.checkbox("Confirmo a desmontagem e a restituição integral dos componentes ao estoque",key=f"sale_components_returned_{sale_id}")
            reason = st.text_area("Justificativa",max_chars=500,key=f"sale_cancel_reason_{sale_id}")
            consent = st.checkbox("Confirmo o cancelamento e suas reversões",key=f"sale_cancel_consent_{sale_id}")
            if st.button("Cancelar venda",disabled=not consent,key=f"sale_cancel_submit_{sale_id}"):
                try:
                    service.cancel(identity,sale_id,reason,key_for(f"sale_cancel_key_{sale_id}"),components_returned=returned)
                except SaleError as error:
                    st.error(str(error))
                else:
                    st.session_state["sale_message"] = "Cancelamento concluído. Histórico preservado e efeitos revertidos quando aplicável."
                    st.rerun()
    if sale["confirmed_at"] is not None:
        with st.expander("Comprovante interno"):
            receipt = service.receipt(identity,sale_id)
            pdf = service.receipt_pdf(identity,sale_id)
            st.download_button("Baixar comprovante (.pdf)",pdf,file_name=f"one-bit-venda-{sale_id}.pdf",
                               mime="application/pdf",key=f"sale_receipt_pdf_{sale_id}")
            st.code(receipt,language=None)
            st.download_button("Baixar comprovante (.txt)",receipt.encode("utf-8"),file_name=f"venda-{sale_id}.txt",mime="text/plain",key=f"sale_receipt_{sale_id}")
    st.subheader("Histórico da venda")
    display_table([
        {"Evento":ACTIONS[event["action"]],"Data de negócio":event["business_on"],
         "Registrado em (Fortaleza)":format_datetime(event["occurred_at"]),
         "Autor (ID)":event["actor_id"],"Justificativa":event["reason"] or ""} for event in detail["events"]
    ],hide_index=True,width="stretch")
