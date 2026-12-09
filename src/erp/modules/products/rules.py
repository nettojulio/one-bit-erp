"""Validação de produtos."""

from erp.core.catalog_rules import normalize_fields
from decimal import Decimal, InvalidOperation
from erp.core.catalog import CatalogError


FIELDS = ('name', 'sku', 'category_id', 'sale_price', 'minimum_stock', 'active')


def normalize(data):
    result = normalize_fields(data,FIELDS)
    if not isinstance(result["sku"], str) or not result["sku"] or len(result["sku"]) > 80:
        raise CatalogError("Informe um SKU com até 80 caracteres.")
    if type(result["category_id"]) is not int or result["category_id"] <= 0:
        raise CatalogError("Escolha uma categoria.")
    if type(result["minimum_stock"]) is not int or not 0 <= result["minimum_stock"] <= 2147483647:
        raise CatalogError("Estoque mínimo deve ser inteiro não negativo.")
    try:
        price = Decimal(str(result["sale_price"]).replace(",", "."))
        if not price.is_finite() or price < 0 or price >= Decimal("1000000000000"):
            raise ValueError
        if price != price.quantize(Decimal("0.01")):
            raise ValueError
    except (InvalidOperation, ValueError):
        raise CatalogError("Preço deve ser não negativo, com até duas casas decimais.") from None
    result["sale_price"] = price
    return result
