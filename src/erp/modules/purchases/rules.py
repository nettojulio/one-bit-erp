"""Validação de entradas e valores da compra, sem acesso ao banco."""

from datetime import date
from decimal import Decimal, InvalidOperation

from erp.core.errors import ServiceError
from erp.core.validation import positive_id,today


def normalize_items(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise ServiceError("A compra deve conter de 1 a 100 itens.")
    normalized = []
    positions = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"product_id","location_id","quantity","unit_cost"}:
            raise ServiceError("Item de compra inválido.")
        product = positive_id(item["product_id"])
        location = positive_id(item["location_id"])
        quantity = item["quantity"]
        if type(quantity) is not int or not 1 <= quantity <= 2147483647:
            raise ServiceError("Quantidade deve ser um inteiro positivo.")
        try:
            cost = Decimal(str(item["unit_cost"]).strip().replace(",", "."))
            if not cost.is_finite() or not Decimal("0") < cost < Decimal("1000000000000"):
                raise ValueError
            if cost != cost.quantize(Decimal("0.01")):
                raise ValueError
            cost = cost.quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            raise ServiceError("Custo unitário deve ser positivo, com até duas casas decimais.") from None
        if (product,location) in positions:
            raise ServiceError("Há um produto repetido no mesmo local. Junte as quantidades em um único item.")
        positions.add((product,location))
        normalized.append(dict(product_id=product,location_id=location,quantity=quantity,unit_cost=cost))
    total = sum((item["quantity"] * item["unit_cost"] for item in normalized), Decimal("0.00"))
    if total >= Decimal("1000000000000"):
        raise ServiceError("O total excede o limite monetário da compra.")
    return sorted(normalized, key=lambda item: (item["product_id"],item["location_id"]))
