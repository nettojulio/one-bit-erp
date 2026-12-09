"""Pendências e atalhos que abrem consultas filtradas, preservando rascunhos."""
import streamlit as st

from erp.core.formatting import format_decimal
from erp.ui.design import page_heading, form_panel


TARGETS = {
    'purchases': ('Compras', 'purchase', 'Consultar', 'DRAFT'),
    'quotes': ('Vendas', 'sale', 'Consultar', 'QUOTE'),
    'deliveries': ('Vendas', 'sale', 'Consultar', 'CONFIRMED'),
    'assembly_open': ('Montagem', 'assembly', 'Consultar ordens', 'OPEN'),
    'assembly_running': ('Montagem', 'assembly', 'Consultar ordens', 'IN_PROGRESS'),
}


def open_pending(key):
    state = st.session_state
    if key in TARGETS:
        module, prefix, view, status = TARGETS[key]
        state['module'] = module
        state[prefix+'_view'] = view
        state[prefix+'_search'] = ''
        state[prefix+'_selected'] = None
        state.pop('_'+prefix+'_selected_focus', None)
        state[prefix+'_results_page'] = 1
        if prefix == 'sale':
            state.pop('_sale_detail_id', None)
            state['sale_status_filter'] = status
            state['_sale_filters'] = {'sale_search':'', 'sale_status_filter':status}
        else:
            state[prefix+'_status'] = status
    elif key == 'low_stock':
        state.update(module='Estoque', inventory_view='Posições de estoque',
                     stock_search='', stock_location=None, stock_low_only=True, stock_results_page=1)
    else:
        kind = 'PAYABLE' if key == 'overdue_payable' else 'RECEIVABLE'
        state['module'] = 'Contas a pagar' if kind == 'PAYABLE' else 'Contas a receber'
        state['finance_view_'+kind] = 'Consultar títulos'
        state['finance_status_'+kind] = 'OPEN'
        state['finance_due_'+kind] = 'OVERDUE'
        state['finance_title_'+kind] = None
        state.pop('_finance_title_'+kind+'_focus', None)
        state['titles_'+kind+'_page'] = 1


def render_home(service, identity):
    page_heading('Início', 'Veja as pendências e escolha por onde continuar.', section='One Bit / Operação')
    data = service.summary(identity)
    if st.button('Atualizar pendências', icon=':material/refresh:', key='home_refresh'):
        st.rerun()
    operation, attention = st.columns(2, gap='large')
    with operation, form_panel('home_operations'):
        st.subheader('Operação')
        for key, label in (
            ('purchases','Compras a receber'), ('quotes','Orçamentos a confirmar'),
            ('deliveries','Vendas a entregar'), ('assembly_open','Montagens a iniciar'),
            ('assembly_running','Montagens em execução'),
        ):
            st.button(f'{label} · {data[key]}', key='home_'+key, width='stretch',
                      icon=':material/arrow_forward:', on_click=open_pending, args=(key,))
        st.caption('Vendas a entregar incluem pedidos cuja montagem ainda precisa ser concluída.')
    with attention, form_panel('home_attention'):
        st.subheader('Atenção')
        for key, label, amount in (
            ('overdue_payable','Contas a pagar vencidas','payable_amount'),
            ('overdue_receivable','Contas a receber vencidas','receivable_amount'),
        ):
            st.button(f'{label} · {data[key]}', key='home_'+key, width='stretch',
                      icon=':material/arrow_forward:', on_click=open_pending, args=(key,))
            st.caption('Total: R$ '+format_decimal(data[amount]))
        st.button(f'Posições abaixo do mínimo · {data["low_stock"]}', key='home_low_stock',
                  width='stretch', icon=':material/inventory_2:', on_click=open_pending, args=('low_stock',))
        st.caption('Disponível = físico − reservado. Considera posições existentes de produtos e locais ativos.')
    st.caption('Pendências atuais, atualizadas ao abrir esta página. Os atalhos abrem consultas; nenhuma operação é confirmada aqui.')
