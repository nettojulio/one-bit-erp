"""Validações das liquidações integrais e dos períodos de caixa."""

from datetime import date

from erp.core.errors import ServiceError
from erp.core.validation import today


METHODS = {"PIX":"Pix","CASH":"Dinheiro","TRANSFER":"Transferência","CARD":"Cartão","OTHER":"Outro"}


def settlement_input(business_on,method,notes):
    if type(business_on) is not date or business_on > today():
        raise ServiceError("Data da liquidação deve ser uma data válida até hoje.")
    if not isinstance(method,str) or method not in METHODS:
        raise ServiceError("Escolha um meio de pagamento ou recebimento válido.")
    if not isinstance(notes,str) or len(notes.strip()) > 500:
        raise ServiceError("Observações devem ter até 500 caracteres.")
    return notes.strip()


def reversal_input(business_on,reason):
    if type(business_on) is not date or business_on > today():
        raise ServiceError("Data do estorno deve ser uma data válida até hoje.")
    if not isinstance(reason,str) or not 3 <= len(reason.strip()) <= 500:
        raise ServiceError("Informe justificativa de estorno entre 3 e 500 caracteres.")
    return reason.strip()


def period(start,end):
    if type(start) is not date or type(end) is not date or not start <= end <= today():
        raise ServiceError("Informe um período válido, com início até o fim e fim até hoje.")
