"""Regras de orçamento/venda de componentes, sem acesso ao banco."""

from decimal import Decimal,InvalidOperation

from erp.core.errors import ServiceError
from erp.core.validation import positive_id


def normalize_service_fee(kind,value):
    try:
        fee = Decimal(str(value).strip().replace(",","."))
        if (kind not in {"COMPONENTS","ASSEMBLY"} or not fee.is_finite()
                or not 0 <= fee < Decimal("1000000000000") or fee != fee.quantize(Decimal("0.01"))
                or (kind == "COMPONENTS" and fee != 0) or (kind == "ASSEMBLY" and fee <= 0)):
            raise ValueError
        return fee.quantize(Decimal("0.01"))
    except (InvalidOperation,ValueError):
        raise ServiceError("Montagem exige valor de serviço positivo com até duas casas decimais; componentes não incluem serviço.") from None


def normalize_sale_items(items):
    if not isinstance(items,list) or not 1 <= len(items) <= 100:
        raise ServiceError("A venda deve conter de 1 a 100 itens.")
    result = []
    seen = set()
    for item in items:
        if not isinstance(item,dict) or set(item) != {"product_id","location_id","quantity","unit_price"}:
            raise ServiceError("Item de venda inválido.")
        product,location = positive_id(item["product_id"]),positive_id(item["location_id"])
        quantity = item["quantity"]
        if type(quantity) is not int or not 1 <= quantity <= 2147483647:
            raise ServiceError("Quantidade deve ser um inteiro positivo.")
        try:
            price = Decimal(str(item["unit_price"]).strip().replace(",","."))
            if not price.is_finite() or not 0 < price < Decimal("1000000000000") or price != price.quantize(Decimal("0.01")):
                raise ValueError
            price = price.quantize(Decimal("0.01"))
        except (InvalidOperation,ValueError):
            raise ServiceError("Preço deve ser positivo, com até duas casas decimais.") from None
        if (product,location) in seen:
            raise ServiceError("Produto repetido no mesmo local. Junte as quantidades em um único item.")
        seen.add((product,location))
        result.append(dict(product_id=product,location_id=location,quantity=quantity,unit_price=price))
    if sum((item["quantity"]*item["unit_price"] for item in result),Decimal("0")) >= Decimal("1000000000000"):
        raise ServiceError("O total excede o limite monetário da venda.")
    return sorted(result,key=lambda item:(item["product_id"],item["location_id"]))
