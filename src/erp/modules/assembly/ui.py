"""Execução das ordens de montagem ligadas às vendas."""

from erp.core.formatting import format_datetime

import streamlit as st

from erp.ui.guidance import assembly_guidance, related_record
from erp.ui.tables import display_table, record_table
from erp.ui.pagination import requested_page, page_controls

from erp.core.validation import today
from erp.core.authorization import ServiceError
from erp.ui.session import key_for
from erp.ui.sections import task_menu,record_picker,focus_key
from erp.ui.design import page_heading,summary,form_panel,status_badge


STATUS = {"OPEN":"Aguardando início","IN_PROGRESS":"Em montagem","COMPLETED":"Concluída","CANCELLED":"Cancelada",
          "ACTIVE":"Reservado","CONSUMED":"Consumido","RELEASED":"Reserva liberada","RETURNED":"Restituído"}


def render_assembly(service,identity):
    page_heading("Montagem de PCs","Da separação das peças à conferência final, com histórico de cada etapa.")
    if message := st.session_state.pop("assembly_message",None):
        st.success(message)
    view = task_menu("Montagem",["Consultar ordens","Histórico da ordem"],key="assembly_view",selection_key="assembly_selected")
    focused = st.session_state.get(focus_key("assembly_selected"))
    if focused is None:
        search_column,status_column = st.columns([3,2])
        query = search_column.text_input("Buscar por cliente, ordem ou venda",key="assembly_search",persist_state="session").strip().casefold()
        states = [None,"OPEN","IN_PROGRESS","COMPLETED","CANCELLED"]
        status = status_column.selectbox("Etapa",states,format_func=lambda value:STATUS.get(value,"Todas"),key="assembly_status",persist_state="session",placeholder='Selecione uma opção…')
        result = service.page(identity,query,status,page=requested_page("assembly_results",(query,status)))
        rows = result["rows"]
        page_controls(result,key="assembly_results",selection_key="assembly_selected")
        summary([("Aguardando início",result["summary"]["OPEN"]),("Em montagem",result["summary"]["IN_PROGRESS"]),("Concluídas",result["summary"]["COMPLETED"])])
        st.caption("Ordens são geradas ao confirmar uma venda de PC com montagem. Selecione uma ordem para consultar " + ("seu histórico." if view == "Histórico da ordem" else "componentes e executar a etapa disponível."))
        if not rows:
            st.info("Nenhuma ordem corresponde à consulta.")
            return
        record_table([{"Ordem":r["id"],"Venda":r["sale_id"],"Cliente":r["customer_name"],"Abertura":r["opened_on"],"Situação":STATUS[r["status"]],"Serviço (R$)":r["service_fee"]} for r in rows],record_ids=[r["id"] for r in rows],selection_key="assembly_selected",context=(query,status,result["page"],view),hide_index=True,width="stretch")
        st.caption("Indicadores incluem todos os resultados dos filtros. Cancelamentos são feitos em Vendas.")
    else:
        rows = service.page(identity,page=st.session_state.get("assembly_results_page",1))["rows"]
        if focused not in {row["id"] for row in rows}:
            rows.append(service.detail(identity,focused)["order"])
    lookup = {r["id"]:r for r in rows}
    selected = record_picker(list(lookup),key="assembly_selected",label="Consultar ordem",format_func=lambda value:f"Ordem #{value} · {lookup[value]['customer_name']} · {STATUS[lookup[value]['status']]}")
    if selected is not None:
        with form_panel("assembly_detail"):
            _detail(service,identity,selected,history_only=view == "Histórico da ordem")


def _detail(service,identity,selected,*,history_only=False):
    detail = service.detail(identity,selected)
    order = detail["order"]
    status_badge(STATUS[order["status"]],"success" if order["status"] == "COMPLETED" else "neutral")
    st.info(assembly_guidance(order))
    st.subheader(f"Ordem #{selected} · {STATUS[order['status']]} · Venda #{order['sale_id']}")
    related_record("Abrir venda vinculada",module="Vendas",record_id=order["sale_id"],selection_key="sale_selected",
                   view_key="sale_view",view="Consultar",detail_key="_sale_detail_id",key="assembly_open_sale")
    if history_only:
        _history(detail)
        return
    st.button("Ver histórico desta ordem",key="assembly_open_history",on_click=_open_history,args=(selected,))
    display_table([{"SKU":r["product_sku"],"Componente":r["product_name"],"Local":r["location_name"],
                   "Quantidade":r["quantity"],"Situação":STATUS[r["status"]]} for r in detail["items"]],hide_index=True,width="stretch")
    if order["status"] == "OPEN":
        with st.form(f"assembly_start_{selected}"):
            business_on = st.date_input(format="DD/MM/YYYY",label="Data de início",value=today(),min_value=order["opened_on"],max_value=today(),key=f"assembly_start_on_{selected}")
            consent = st.checkbox("Conferi e separei todos os componentes; confirmo o consumo da reserva",key=f"assembly_start_consent_{selected}")
            submitted = st.form_submit_button("Iniciar montagem",key=f"assembly_start_submit_{selected}")
        if submitted:
            if not consent:
                st.error("Confirme a conferência e a separação dos componentes.")
            else:
                try:
                    service.start(identity,selected,business_on,key_for(f"assembly_start_key_{selected}"))
                except ServiceError as error:
                    st.error(str(error))
                else:
                    st.session_state["assembly_message"] = "Montagem iniciada; componentes consumidos uma única vez."
                    st.rerun()
    if order["status"] == "IN_PROGRESS":
        with st.form(f"assembly_complete_{selected}"):
            business_on = st.date_input(format="DD/MM/YYYY",label="Data de conclusão",value=today(),min_value=order["started_on"],max_value=today(),key=f"assembly_complete_on_{selected}")
            notes = st.text_area("Testes e conferência final (compatibilidade, inicialização e funcionamento)",max_chars=1000,key=f"assembly_notes_{selected}")
            consent = st.checkbox("Confirmo a montagem e os testes registrados",key=f"assembly_complete_consent_{selected}")
            submitted = st.form_submit_button("Concluir montagem",key=f"assembly_complete_submit_{selected}")
        if submitted:
            if not consent:
                st.error("Confirme a conclusão e os testes antes de registrar.")
            else:
                try:
                    service.complete(identity,selected,business_on,notes,key_for(f"assembly_complete_key_{selected}"))
                except ServiceError as error:
                    st.error(str(error))
                else:
                    st.session_state["assembly_message"] = "Montagem concluída. Registre a entrega na área Vendas."
                    st.rerun()
    if order["completion_notes"]:
        st.write("Conferência final: "+order["completion_notes"])
    if order["status"] == "COMPLETED":
        st.info("Montagem concluída. Consulte a venda para registrar ou conferir a entrega.")


def _open_history(selected):
    st.session_state["assembly_view"] = "Histórico da ordem"
    st.session_state[focus_key("assembly_selected")] = selected


def _history(detail):
    st.subheader("Histórico da montagem")
    actions = {"OPENED":"Ordem aberta e peças reservadas","STARTED":"Montagem iniciada","COMPLETED":"Montagem concluída","CANCELLED":"Montagem cancelada"}
    display_table([{"Evento":actions[r["action"]],"Data de negócio":r["business_on"],"Autor (ID)":r["actor_id"],
                   "Registrado em (Fortaleza)":format_datetime(r["occurred_at"]),
                   "Observações":r["notes"] or ""} for r in detail["events"]],hide_index=True,width="stretch")
