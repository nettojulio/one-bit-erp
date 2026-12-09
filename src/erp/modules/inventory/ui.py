"""Saldo, contagem física com confirmação e histórico preservado."""

import hashlib
from erp.core.formatting import format_datetime

import streamlit as st

from erp.ui.tables import display_table
from erp.ui.guidance import related_record
from erp.modules.inventory.movements import KINDS, ORIGINS
from erp.ui.pagination import requested_page, page_controls

from erp.core.errors import ServiceError
from erp.modules.inventory.rules import count_input
from erp.ui.session import key_for
from erp.ui.design import page_heading,summary,form_panel,status_badge,primary_button


def render_stock(service,catalog,identity):
    heading,action = st.columns([5,1],vertical_alignment="center")
    with heading:
        page_heading("Estoque","Consulte o disponível, confira reservas e registre a contagem das peças.",section="Operação / Inventário")
    with action:
        primary_button("Nova contagem",skin_key="inventory_new",key="inventory_new",icon=":material/add:",width="stretch",on_click=_open_count)
    if message := st.session_state.pop("inventory_message", None):
        st.success(message)
    if next_view := st.session_state.pop("_inventory_next_view",None):
        st.session_state["inventory_view"] = next_view
    view = st.pills("Visualização",["Posições de estoque","Movimentações","Nova contagem","Histórico de contagens"],default=None if "inventory_view" in st.session_state else "Posições de estoque",
                    required=True,key="inventory_view",label_visibility="collapsed",persist_state="session",on_change=_change_view)
    if view == "Movimentações":
        _movements(service,identity)
        return
    if view == "Nova contagem":
        st.button("Voltar ao estoque",icon=":material/arrow_back:",key="inventory_back",on_click=_close_count)
        with form_panel("inventory_count"):
            st.subheader("Registrar contagem física")
            _count_form(service,catalog,identity)
        return
    if view == "Histórico de contagens":
        _history(service,identity)
        return
    search_column,location_column = st.columns([3,1],vertical_alignment="bottom")
    search = search_column.text_input("Buscar produto por nome ou SKU",key="stock_search",persist_state="session",placeholder="Ex.: processador ou DEMO-SSD")
    locations = [row["name"] for row in service.stock_locations(identity,search)]
    if st.session_state.get("stock_location") not in [None,*locations]:
        st.session_state["stock_location"] = None
    location = location_column.selectbox("Local de estoque",[None,*locations],key="stock_location",persist_state="session",
                                         format_func=lambda value:value or "Todos os locais",placeholder='Selecione uma opção…')
    low_only = st.checkbox("Somente abaixo do mínimo",key="stock_low_only",persist_state="session")
    result = service.stock_page(identity,search,location,low_only=low_only,
                                page=requested_page("stock_results",(search,location,low_only)))
    rows = result["rows"]
    page_controls(result,key="stock_results")
    summary([("Unidades físicas",result["summary"]["quantity"]),
             ("Unidades reservadas",result["summary"]["reserved"]),
             ("Disponíveis para venda",result["summary"]["available"])])
    if not rows:
        if search.strip() or location or low_only:
            st.info("Nenhuma posição corresponde aos filtros. Ajuste a busca, o local ou a opção abaixo do mínimo.")
        else:
            st.info("Nenhuma posição encontrada. Receba uma compra ou registre uma contagem para criar a posição.")
    else:
        table,detail = st.columns([3,1],gap="large",vertical_alignment="top")
        with table:
            selected = display_table([
                {"SKU":row["sku"],"Produto":row["name"],"Local":row["location_name"],
                 "Físico":row["quantity"],"Reservado":row["reserved"],"Disponível":row["available"]} for row in rows
            ],hide_index=True,width="stretch",key="inventory_grid",on_select="rerun",selection_mode="single-row")
        options = {(row["product_id"],row["location_id"]):row for row in rows}
        event = (tuple(options),tuple(selected.selection.rows))
        if (selected.selection.rows and 0 <= selected.selection.rows[0] < len(rows)
                and event != st.session_state.get("inventory_selection_event")):
            row = rows[selected.selection.rows[0]]
            st.session_state["inventory_position"] = (row["product_id"],row["location_id"])
        st.session_state["inventory_selection_event"] = event
        if st.session_state.get("inventory_position") not in options:
            st.session_state["inventory_position"] = next(iter(options))
        with detail,form_panel("stock_detail"):
            key = st.selectbox("Posição selecionada",list(options),key="inventory_position",
                               format_func=lambda value:f"{options[value]['name']} · {options[value]['location_name']}",placeholder='Selecione uma opção…')
            row = options[key]
            product = catalog.for_entity("products").get(identity,row["product_id"])
            stock_location = catalog.for_entity("stock_locations").get(identity,row["location_id"])
            st.subheader(row["name"])
            st.caption(f"{row['sku']} · {row['location_name']}")
            st.metric("Físico",row["quantity"])
            st.metric("Reservado",row["reserved"])
            st.metric("Disponível",row["available"])
            low = row["available"] < product["minimum_stock"]
            label = "Sem disponível" if row["available"] == 0 else "Abaixo do mínimo" if low else "Disponível"
            status_badge(label,"warning" if low or row["available"] == 0 else "success")
            st.caption(f"Estoque mínimo: {product['minimum_stock']} unidades")
            active = product["active"] and stock_location["active"]
            primary_button("Conferir posição",skin_key="inventory_check",key="inventory_check_position",icon=":material/fact_check:",
                      width="stretch",disabled=not active,on_click=_open_count,args=key)
            if not active:
                st.caption("Reative o produto e o local em Cadastros para registrar uma contagem.")
    st.caption("Totais incluem todas as posições dos filtros. Disponível = físico − reservado.")


def _open_count(product_id=None,location_id=None):
    st.session_state["inventory_count_open"] = True
    st.session_state["inventory_view"] = "Nova contagem"
    st.session_state.pop("inventory_marker",None)
    if product_id is not None:
        st.session_state["inventory_product_search"] = ""
        st.session_state["inventory_location_search"] = ""
        st.session_state["inventory_product"] = product_id
        st.session_state["inventory_location"] = location_id


def _change_view():
    st.session_state["inventory_count_open"] = st.session_state.get("inventory_view") == "Nova contagem"


def _close_count():
    st.session_state["inventory_count_open"] = False
    st.session_state["inventory_view"] = "Posições de estoque"


def _history(service,identity):
    st.subheader("Histórico de contagens")
    result = service.history_page(identity,page=requested_page("inventory_history",()))
    history = result["rows"]
    page_controls(result,key="inventory_history")
    if history:
        display_table([
            {"Contagem":row["id"],"SKU":row["product_sku"],"Produto":row["product_name"],"Local":row["location_name"],
             "Físico anterior":row["quantity_before"],"Reservado":row["reserved_before"],"Contado":row["counted_quantity"],
             "Ajuste":row["delta"],"Corrige contagem":row["corrects_id"],"Justificativa":row["reason"],
             "Autor (ID)":row["created_by"],"Registrado em (Fortaleza)":
             format_datetime(row["created_at"])}
            for row in history
        ],hide_index=True,width="stretch")
        st.caption("Histórico paginado, incluindo produtos/locais inativados. Contagens sem diferença também ficam registradas.")
    else:
        st.info("Nenhuma contagem física registrada.")


def _count_form(service,catalog,identity):
    st.caption("Conte as peças fisicamente presentes no local, incluindo as reservadas. A contagem usa a data atual e não movimenta o financeiro.")
    product_column,location_column = st.columns(2)
    product_search = product_column.text_input("Buscar produto para contagem por nome", key="inventory_product_search",persist_state="session")
    location_search = location_column.text_input("Buscar local para contagem por nome", key="inventory_location_search",persist_state="session")
    products = {row["id"]:row for row in catalog.list(identity,"products",product_search,active_only=True)}
    locations = {row["id"]:row for row in catalog.list(identity,"stock_locations",location_search,active_only=True)}
    if not products or not locations:
        for matches, entity, search, label, destination in (
            (products, "products", product_search, "produto", "Produtos"),
            (locations, "stock_locations", location_search, "local de estoque", "Locais de estoque"),
        ):
            if matches:
                continue
            has_active = bool(catalog.list(identity,entity,active_only=True)) if search.strip() else False
            if has_active:
                st.info(f"Nenhum {label} encontrado para a busca informada. Altere ou limpe o campo de busca.")
            else:
                st.info(f"Nenhum {label} ativo cadastrado. Acesse Cadastros → {destination} e cadastre ou ative um registro antes de fazer a contagem.")
        return
    product_id = st.selectbox("Produto contado", list(products), key="inventory_product",persist_state="session",
                              format_func=lambda value:f"{products[value]['sku']} — {products[value]['name']}",placeholder='Selecione o produto contado…')
    location_id = st.selectbox("Local contado", list(locations), key="inventory_location",persist_state="session",
                               format_func=lambda value:locations[value]["name"],placeholder='Selecione o local contado…')
    marker = (product_id,location_id)
    refresh = st.button("Atualizar saldo para nova conferência", key="inventory_refresh")
    if refresh or st.session_state.get("inventory_marker") != marker:
        st.session_state["inventory_snapshot"] = service.position(identity,product_id,location_id)
        st.session_state["inventory_marker"] = marker
        st.session_state.pop("inventory_count_request",None)
    position = st.session_state["inventory_snapshot"]
    token = key_for("inventory_count_request")
    st.write(f"Saldo lido: físico {position['quantity']} · reservado {position['reserved']} · disponível {position['quantity']-position['reserved']}")
    st.caption("Se o saldo ou as reservas mudarem após esta leitura, atualize e confira novamente antes de salvar.")
    quantity_text = st.text_input("Quantidade física contada", value=str(position["quantity"]),
                                  max_chars=19, key=f"inventory_quantity_{token}",persist_state="session")
    reason = st.text_area("Justificativa da contagem", max_chars=500, key=f"inventory_reason_{token}",persist_state="session")
    correction_text = st.text_input("ID da contagem anterior corrigida (opcional)", max_chars=19,
                                    key=f"inventory_correction_{token}",persist_state="session")
    valid = False
    quantity, corrects_id = None, None
    try:
        quantity = int(quantity_text)
        corrects_id = int(correction_text) if correction_text.strip() else None
        count_input(quantity,reason,position["revision"])
        if corrects_id is not None and corrects_id <= 0:
            raise ValueError
        if quantity < position["reserved"]:
            raise ServiceError("A quantidade contada não pode ser inferior ao reservado.")
        valid = True
    except ValueError:
        st.error("Informe quantidades e IDs inteiros válidos.")
    except ServiceError as error:
        if reason or quantity is None or quantity < 0 or quantity < position["reserved"]:
            st.error(str(error))
    confirmed = False
    if valid:
        delta = quantity-position["quantity"]
        st.write(f"Ajuste proposto: {delta:+d} · físico final {quantity} · disponível final {quantity-position['reserved']}")
        signature = hashlib.sha256(f"{quantity}|{reason}|{corrects_id}".encode()).hexdigest()[:16]
        confirmed = st.checkbox("Confirmo a quantidade, a justificativa e o ajuste apresentado",
                                key=f"inventory_consent_{token}_{signature}")
    if primary_button("Registrar contagem",skin_key="inventory_submit",disabled=not (valid and confirmed),key="inventory_submit",icon=":material/check:"):
        try:
            row = service.count(identity,product_id,location_id,quantity,reason,position["revision"],token,
                                corrects_id=corrects_id)
        except ServiceError as error:
            st.error(str(error))
        else:
            st.session_state["inventory_message"] = f"Contagem #{row['id']} registrada; ajuste {row['delta']:+d}. Histórico preservado."
            st.session_state.pop("inventory_marker",None)
            st.session_state["inventory_count_open"] = False
            st.session_state["_inventory_next_view"] = "Histórico de contagens"
            st.rerun()


def _movements(service, identity):
    st.subheader("Movimentações de estoque")
    search_col,location_col,origin_col = st.columns(3)
    search = search_col.text_input("Buscar produto por nome ou SKU",key="movement_search",persist_state="session")
    locations = {row["id"]:row["name"] for row in service.movement_locations(identity)}
    location = location_col.selectbox("Local",[None,*locations],format_func=lambda value:locations.get(value,"Todos"),key="movement_location",persist_state="session",placeholder='Selecione uma opção…')
    origin = origin_col.selectbox("Origem",[None,*ORIGINS],format_func=lambda value:ORIGINS.get(value,"Todas"),key="movement_origin",persist_state="session",placeholder='Selecione uma opção…')
    kind = st.selectbox("Operação",[None,*KINDS],format_func=lambda value:KINDS.get(value,"Todas"),key="movement_kind",persist_state="session",placeholder='Selecione uma opção…')
    start = end = None
    if st.checkbox("Filtrar por período",key="movement_period",persist_state="session"):
        left,right = st.columns(2)
        start = left.date_input("Início",format="DD/MM/YYYY",value=today().replace(day=1),key="movement_start",persist_state="session")
        end = right.date_input("Fim",format="DD/MM/YYYY",value=today(),key="movement_end",persist_state="session")
    try:
        result = service.movements(identity,search,location,origin,start,end,kind,
                                   page=requested_page("movement_results",(search,location,origin,start,end,kind)))
    except ServiceError as error:
        st.error(str(error))
        return
    page_controls(result,key="movement_results")
    summary([("Movimentos",result["total"]),("Entradas (unidades)",result["summary"]["inflows"]),
             ("Saídas (unidades)",result["summary"]["outflows"]),("Variação líquida",result["summary"]["net"])],key="stock_movements")
    st.caption("Movimentos físicos; reservas não alteram o físico e são consultadas nas posições de estoque. Totais abrangem todos os resultados dos filtros; variação líquida não é saldo disponível.")
    rows = result["rows"]
    if not rows:
        st.info("Nenhum movimento corresponde aos filtros informados.")
        return
    def document(row):
        if row["origin"] == "INVENTORY":
            return f"Contagem #{row['inventory_count_id']}"
        if row["origin"] == "ASSEMBLY":
            return f"Montagem #{row['assembly_id']} · Venda #{row['sale_id']}"
        return f"Compra #{row['purchase_id']}" if row["purchase_id"] else f"Venda #{row['sale_id']}"
    display_table([{"Movimento":row["id"],"Data":row["business_on"],"SKU":row["product_sku"],"Produto":row["product_name"],
                   "Local":row["location_name"],"Operação":KINDS[row["kind"]],"Quantidade (+/−)":row["quantity"],
                   "Documento":document(row),"Reverte movimento":row["reversal_of"],"Autor":row["author_name"],
                   "Autor (ID)":row["created_by"],"Registrado em (Fortaleza)":format_datetime(row["created_at"])}
                  for row in rows],hide_index=True,width="stretch")
    lookup = {row["id"]:row for row in rows}
    if st.session_state.get("movement_selected") not in lookup:
        st.session_state["movement_selected"] = None
    selected = st.selectbox("Consultar documento do movimento",list(lookup),index=None,key="movement_selected",
                            format_func=lambda value:f"Movimento #{value} · {document(lookup[value])}",placeholder='Selecione uma opção…')
    if selected is not None:
        row = lookup[selected]
        st.write(document(row))
        if row["reason"]:
            st.write("Justificativa da contagem: "+row["reason"])
        if row["origin"] == "INVENTORY":
            st.write(f"Físico anterior: {row['quantity_before']} · reservado na contagem: {row['reserved_before']} · contado: {row['counted_quantity']}")
            if row["corrects_id"]:
                st.write(f"Corrige a contagem #{row['corrects_id']}")
            st.caption("Consulte Histórico de contagens para a contagem vinculada; ajustes são corrigidos por nova contagem, preservando o histórico.")
        elif row["origin"] == "PURCHASE":
            related_record("Abrir compra de origem",module="Compras",record_id=row["purchase_id"],selection_key="purchase_selected",
                           view_key="purchase_view",view="Consultar",key="movement_open_purchase")
        elif row["origin"] == "ASSEMBLY":
            related_record("Abrir montagem de origem",module="Montagem",record_id=row["assembly_id"],selection_key="assembly_selected",
                           view_key="assembly_view",view="Consultar ordens",key="movement_open_assembly")
        else:
            related_record("Abrir venda de origem",module="Vendas",record_id=row["sale_id"],selection_key="sale_selected",
                           view_key="sale_view",view="Consultar",detail_key="_sale_detail_id",key="movement_open_sale")
