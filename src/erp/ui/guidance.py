"""Orientações de próxima ação; os serviços continuam validando cada operação."""
import streamlit as st

from erp.ui.sections import focus_key


def purchase_guidance(purchase, title):
    if purchase['status'] == 'CANCELLED':
        return 'Compra cancelada. Consulte o histórico; os efeitos aplicáveis já foram revertidos.'
    if purchase['status'] == 'DRAFT':
        return 'Próxima ação: confira os itens e confirme o recebimento integral. Isso registra a entrada no estoque e gera a conta a pagar.'
    if title is None:
        return 'Recebimento registrado. Título financeiro ausente: solicite uma conferência ao responsável.'
    if title['status'] == 'OPEN':
        return 'Próxima ação: acompanhe o vencimento e registre o pagamento em Contas a pagar. A compra já foi recebida.'
    return 'Recebimento e pagamento concluídos. Consulte os itens e o histórico da compra.'


def sale_guidance(sale, order, title):
    if sale['status'] == 'CANCELLED':
        return 'Venda cancelada. Consulte o histórico das reversões; não há nova entrega disponível.'
    if sale['status'] == 'QUOTE':
        return 'Próxima ação: confira os itens e confirme a venda. A confirmação gera o título e baixa ou reserva as peças conforme o tipo de venda.'
    if order and order['status'] in {'OPEN','IN_PROGRESS'}:
        return 'Próxima ação operacional: '+ ('inicie' if order['status'] == 'OPEN' else 'conclua') +' a ordem na área Montagem. A entrega aguarda a conclusão da montagem.'
    if sale['status'] == 'CONFIRMED':
        return 'Próxima ação operacional: confira o pedido e registre a entrega integral. Consulte também a situação da conta a receber.'
    if title is None:
        return 'Entrega registrada. Título financeiro ausente: solicite uma conferência ao responsável.'
    if title['status'] == 'OPEN':
        return 'Entrega concluída. Próxima ação financeira: acompanhe o vencimento e registre o recebimento em Contas a receber.'
    return 'Entrega e recebimento concluídos. Comprovante e histórico disponíveis para consulta.'


def assembly_guidance(order):
    if order.get('sale_status') == 'DELIVERED':
        return 'Montagem concluída e venda entregue. Consulte o histórico e a situação financeira na venda vinculada.'
    return {
        'OPEN':'Próxima ação: separe e confira as peças reservadas, depois registre o início da montagem.',
        'IN_PROGRESS':'Próxima ação: execute a montagem, realize os testes e registre a conferência final para concluir.',
        'COMPLETED':'Montagem concluída. Próxima ação: registre a entrega na venda vinculada.',
        'CANCELLED':'Ordem cancelada pela venda. Consulte o histórico; não execute novas etapas.',
    }[order['status']]


def title_guidance(title):
    if title['status'] == 'CANCELLED':
        return 'Título cancelado pela operação de origem. Consulte o histórico financeiro.'
    if title['status'] == 'SETTLED':
        return 'Título liquidado. Consulte o histórico; use estorno somente para corrigir a liquidação, com justificativa.'
    return 'Próxima ação: confira o valor e o vencimento e registre '+('o pagamento' if title['kind'] == 'PAYABLE' else 'o recebimento')+'. O caixa será movimentado após a confirmação.'


def _open_related(module, record_id, selection_key, view_key, view, detail_key=None):
    st.session_state['module'] = module
    st.session_state[view_key] = view
    st.session_state[selection_key] = record_id
    st.session_state[detail_key or focus_key(selection_key)] = record_id


def related_record(label, *, module, record_id, selection_key, view_key, view, key, detail_key=None):
    st.button(label,key=key,icon=':material/arrow_forward:',on_click=_open_related,
              args=(module,record_id,selection_key,view_key,view,detail_key))
