"""Validação de categorias."""

from erp.core.catalog_rules import normalize_fields


FIELDS = ('name', 'active')


def normalize(data):
    result = normalize_fields(data,FIELDS)
    return result
