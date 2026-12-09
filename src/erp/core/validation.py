"""Datas, IDs e chaves de operação compartilhados, sem acesso ao banco."""

from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from erp.core.errors import ServiceError


def today():
    return datetime.now(ZoneInfo("America/Fortaleza")).date()


def operation_key(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise ServiceError("Identificador da operação inválido. Atualize a página.") from None


def positive_id(value):
    if type(value) is not int or value <= 0:
        raise ServiceError("Selecione um cadastro válido.")
    return value


def validate_dates(ordered_on, due_on):
    if type(ordered_on) is not date or type(due_on) is not date or ordered_on > today() or due_on < ordered_on:
        raise ServiceError("Confira as datas: pedido até hoje e vencimento igual ou posterior ao pedido.")
