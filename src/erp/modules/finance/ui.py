"""Títulos, liquidações e caixa consolidado do ERP."""

from erp.core.formatting import format_datetime

import streamlit as st

from erp.core.formatting import format_decimal

from erp.ui.guidance import title_guidance, related_record
from erp.ui.tables import display_table, record_table
from erp.ui.pagination import requested_page, page_controls

from erp.modules.finance.rules import METHODS
from erp.core.validation import today
from erp.core.authorization import ServiceError
from erp.ui.session import key_for
from erp.ui.sections import task_menu,record_picker,focus_key
from erp.ui.design import page_heading,summary,form_panel,status_badge


STATUS = {"OPEN":"Aberto","SETTLED":"Liquidado","CANCELLED":"Cancelado","ACTIVE":"Ativa","REVERSED":"Estornada"}


def _origin(title):
    return f"Venda #{title['sale_id']}" if title["sale_id"] else f"Compra #{title['purchase_id']}"


def render_titles(service,identity,kind):
    payable = kind == "PAYABLE"
    page_heading("Contas a pagar" if payable else "Contas a receber",
                 "Acompanhe vencimentos, liquide títulos e consulte pagamentos e estornos.",section="Financeiro")
    if message := st.session_state.pop("finance_message",None):
        st.success(message)
    key = f"finance_title_{kind}"
    view = task_menu("Financeiro",["Consultar títulos","Histórico de liquidações"],key=f"finance_view_{kind}",selection_key=key)
    focused = st.session_state.get(focus_key(key))
    if focused is None:
        status_column,due_column = st.columns(2)
        status = status_column.selectbox("Situação",[None,"OPEN","SETTLED","CANCELLED"],format_func=lambda value:STATUS.get(value,"Todas"),key=f"finance_status_{kind}",persist_state="session",placeholder='Selecione uma opção…')
        due = due_column.selectbox("Vencimento de títulos abertos",[None,"OVERDUE","TODAY","FUTURE"],format_func=lambda value:{None:"Todos","OVERDUE":"Vencidos","TODAY":"Vencem hoje","FUTURE":"A vencer"}[value],key=f"finance_due_{kind}",persist_state="session",placeholder='Selecione uma opção…')
        result = service.titles_page(identity,kind,status,due,
                                     page=requested_page("titles_"+kind,(status,due)))
        rows = result["rows"]
        page_controls(result,key="titles_"+kind,selection_key=key)
        summary([("Títulos na consulta",result["total"]),("Saldo aberto na consulta",f"R$ {format_decimal(result['summary']['balance'])}"),("Vencidos na consulta",result["summary"]["overdue"])])
        if not rows:
            st.info("Nenhum título corresponde à consulta. Contas a pagar nascem do recebimento da compra; contas a receber, da confirmação da venda.")
            return
        record_table([{"Título":r["id"],"Origem":_origin(r),"Cliente/fornecedor":r["party"],"Valor (R$)":r["amount"],"Saldo aberto (R$)":r["balance"],"Vencimento":r["due_on"],"Situação":STATUS[r["status"]],"Vencido":r["overdue"]} for r in rows],record_ids=[r["id"] for r in rows],selection_key=key,context=(kind,status,due,result["page"],view),hide_index=True,width="stretch")
        st.caption("Indicadores incluem todos os resultados dos filtros. Selecione um título para " + ("ver suas liquidações e estornos." if view == "Histórico de liquidações" else "consultar e liquidar ou estornar."))
    else:
        title = service.detail(identity,focused)["title"]
        rows = service.titles_page(identity,kind,page=st.session_state.get("titles_"+kind+"_page",1))["rows"]
        if title["kind"] == kind and focused not in {row["id"] for row in rows}:
            rows.append(title)
    selected = record_picker([r["id"] for r in rows],key=key,label="Consultar título",format_func=lambda value:f"Título #{value}")
    if selected is not None:
        with form_panel("finance_detail"):
            _detail(service,identity,selected,payable,history_only=view == "Histórico de liquidações")


def _detail(service,identity,selected,payable,*,history_only=False):
    detail = service.detail(identity,selected)
    title = detail["title"]
    status_badge(STATUS[title["status"]],"success" if title["status"] == "SETTLED" else "neutral")
    st.info(title_guidance(title))
    st.subheader(f"Título #{selected} · {STATUS[title['status']]} · {_origin(title)}")
    st.write(f"{title['party']} · R$ {format_decimal(title['amount'])} · vencimento {title['due_on']:%d/%m/%Y}")
    if title["sale_id"]:
        related_record("Abrir venda de origem",module="Vendas",record_id=title["sale_id"],selection_key="sale_selected",
                       view_key="sale_view",view="Consultar",detail_key="_sale_detail_id",key="title_open_sale")
    elif title["purchase_id"]:
        related_record("Abrir compra de origem",module="Compras",record_id=title["purchase_id"],selection_key="purchase_selected",
                       view_key="purchase_view",view="Consultar",key="title_open_purchase")
    kind = "PAYABLE" if payable else "RECEIVABLE"
    if history_only:
        _settlement_history(detail)
        return
    st.caption("Liquidação integral em BRL; o movimento de caixa ocorre na liquidação.")
    st.button("Ver histórico deste título",key=f"finance_history_{kind}",on_click=_open_history,args=(kind,selected))
    if title["status"] == "OPEN":
        cycle = detail["settlements"][0]["id"] if detail["settlements"] else "initial"
        action = "Pagar" if payable else "Receber"
        with st.form(f"finance_settle_{selected}_{cycle}"):
            settled_on = st.date_input("Data do pagamento" if payable else "Data do recebimento",format="DD/MM/YYYY",value=today(),min_value=title["origin_on"],max_value=today(),key=f"finance_settled_on_{selected}_{cycle}")
            method = st.selectbox("Meio de pagamento/recebimento",list(METHODS),format_func=lambda value:METHODS[value],key=f"finance_method_{selected}_{cycle}",placeholder='Selecione o meio de pagamento…')
            notes = st.text_area("Observações (opcional)",max_chars=500,key=f"finance_notes_{selected}_{cycle}")
            consent = st.checkbox(f"Confirmo {action.lower()} integralmente R$ {format_decimal(title['amount'])}",key=f"finance_settle_consent_{selected}_{cycle}")
            submitted = st.form_submit_button(f"{action} título",key=f"finance_settle_submit_{selected}_{cycle}")
        if submitted:
            if not consent:
                st.error("Confira o valor e confirme a liquidação integral.")
            else:
                try:
                    service.settle(identity,selected,settled_on,method,key_for(f"finance_settle_key_{selected}_{cycle}"),notes=notes)
                except ServiceError as error:
                    st.error(str(error))
                else:
                    st.session_state["finance_message"] = "Título liquidado e movimento de caixa registrado."
                    st.rerun()
    active = next((r for r in detail["settlements"] if r["status"] == "ACTIVE"),None)
    if title["status"] == "SETTLED" and active:
        settlement_id = active["id"]
        with st.expander("Estornar liquidação"):
            st.caption("O estorno registra o efeito inverso no caixa na data informada e reabre o título. Não cancela a compra ou a venda.")
            with st.form(f"finance_reverse_{settlement_id}"):
                reversed_on = st.date_input("Data do estorno",format="DD/MM/YYYY",value=today(),min_value=active["settled_on"],max_value=today(),key=f"finance_reversed_on_{settlement_id}")
                reason = st.text_area("Justificativa do estorno",max_chars=500,key=f"finance_reason_{settlement_id}")
                consent = st.checkbox("Confirmo o estorno integral e a reabertura do título",key=f"finance_reverse_consent_{settlement_id}")
                submitted = st.form_submit_button("Estornar liquidação",key=f"finance_reverse_submit_{settlement_id}")
            if submitted:
                if not consent:
                    st.error("Confirme o estorno e a reabertura do título.")
                else:
                    try:
                        service.reverse(identity,settlement_id,reversed_on,reason,key_for(f"finance_reverse_key_{settlement_id}"))
                    except ServiceError as error:
                        st.error(str(error))
                    else:
                        st.session_state["finance_message"] = "Liquidação estornada. Título reaberto e histórico preservado."
                        st.rerun()
    elif title["status"] == "CANCELLED":
        st.info("Título cancelado pela operação de origem. Histórico financeiro preservado.")
    elif title["status"] == "SETTLED":
        st.error("Título liquidado sem liquidação ativa. Contate o responsável para conferir a integridade.")


def _open_history(kind,selected):
    st.session_state[f"finance_view_{kind}"] = "Histórico de liquidações"
    st.session_state[focus_key(f"finance_title_{kind}")] = selected


def _settlement_history(detail):
    if detail["settlements"]:
        st.subheader("Liquidações e estornos")
        display_table([{"Liquidação":r["id"],"Data":r["settled_on"],"Valor (R$)":r["amount"],"Meio":METHODS[r["method"]],
                       "Situação":STATUS[r["status"]],"Autor (ID)":r["created_by"],"Estorno":r["reversed_on"],
                       "Justificativa":r["reversal_reason"] or ""} for r in detail["settlements"]],hide_index=True,width="stretch")
        display_table([{"Evento":"Liquidação" if r["action"] == "SETTLED" else "Estorno","Liquidação":r["settlement_id"],
                       "Data de negócio":r["business_on"],"Autor (ID)":r["actor_id"],"Observações":r["notes"],
                       "Registrado em (Fortaleza)":format_datetime(r["occurred_at"])}
                      for r in detail["events"]],hide_index=True,width="stretch")

    else:
        st.info("Nenhuma liquidação registrada para este título.")


def render_cashflow(service,identity):
    page_heading("Fluxo de caixa","Entradas, saídas e estornos conciliados com as operações do ERP.",section="Financeiro")
    view = task_menu("Fluxo de caixa",["Resumo","Movimentações","Conciliação"],key="finance_cash_view")
    if view == "Conciliação":
        reconciliation = service.reconcile(identity)
        if reconciliation["inconsistent"]:
            st.error(f"Conciliação: {reconciliation['inconsistent']} títulos inconsistentes entre origem, liquidação e caixa. Contate o responsável.")
        else:
            st.success(f"Conciliação conferida: {reconciliation['checked']} títulos com valores, situação e caixa coerentes.")
        st.caption("Conferência de todos os títulos e movimentos, independente do período consultado.")
        return
    st.caption("Caixa consolidado do ERP, saldo inicial zero. Valores não representam lucro nem saldo bancário externo.")
    if view == "Resumo":
        overview = service.overview(identity)
        summary([(label,f"R$ {format_decimal(overview[key])}") for label,key in zip(["A pagar aberto","A receber aberto","A pagar vencido","A receber vencido"],["payable","receivable","overdue_payable","overdue_receivable"])],key="overview")
    start_column,end_column = st.columns(2)
    start = start_column.date_input("Início do período",format="DD/MM/YYYY",value=today().replace(day=1),max_value=today(),key="finance_cash_start",persist_state="session")
    end = end_column.date_input("Fim do período",format="DD/MM/YYYY",value=today(),max_value=today(),key="finance_cash_end",persist_state="session")
    try:
        report = service.cashflow(identity,start,end,page=requested_page("cash_results",(start,end)),page_size=25)
    except ServiceError as error:
        st.error(str(error))
        return
    summary([(label,f"R$ {format_decimal(report[key])}") for label,key in zip(["Saldo anterior","Entradas no período","Saídas no período","Saldo final"],["opening","inflows","outflows","closing"])],key="cash")
    if view == "Movimentações":
        _cash_movements(report)
    elif not report["movement_count"]:
        st.info("Nenhum movimento de caixa no período.")
    else:
        st.caption(f"{report['movement_count']} movimentos no período. Abra Movimentações para consultar os lançamentos.")


def _cash_movements(report):
    page_controls({**report,"rows":report["movements"],"total":report["movement_count"]},key="cash_results")
    if report["movements"]:
        display_table([{"Data":r["business_on"],"Título":r["title_id"],"Origem":_origin(r),"Cliente/fornecedor":r["party"],
                       "Liquidação":r["settlement_id"],"Evento":"Liquidação" if r["action"] == "SETTLED" else "Estorno",
                       "Entrada/saída (R$)":r["signed_amount"],"Meio":METHODS[r["method"]],"Autor (ID)":r["actor_id"]}
                      for r in report["movements"]],hide_index=True,width="stretch")
    else:
        st.info("Nenhum movimento de caixa no período.")
    st.caption(f"{report['movement_count']} movimentos no período. Os totais incluem todos os movimentos, independente da página. Saldo final = anterior + entradas − saídas.")
