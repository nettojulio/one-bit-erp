"""Apresentação brasileira compartilhada, independente da interface e do banco."""

from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

BRAND_NAME = "One Bit"
COMPANY_NAME = "One Bit Atacado e Varejo de Produtos de Informática"
LOCAL_TIMEZONE = ZoneInfo("America/Fortaleza")


def format_decimal(value):
    """Formata apenas a apresentação; não altera o valor usado nos cálculos."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(amount, ",.2f").translate(str.maketrans({",": ".", ".": ","}))


def format_date(value):
    if value is None:
        return ""
    return value.strftime("%d/%m/%Y")


def format_datetime(value):
    if value is None:
        return ""
    if value.tzinfo is None:
        raise ValueError("O horário precisa incluir o fuso de origem.")
    return value.astimezone(LOCAL_TIMEZONE).strftime("%d/%m/%Y %H:%M:%S")
