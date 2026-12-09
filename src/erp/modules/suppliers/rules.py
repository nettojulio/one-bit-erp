"""Validação de fornecedores."""

from erp.core.catalog_rules import normalize_contact


FIELDS = ('name', 'email', 'phone', 'active')


def normalize(data):
    result = normalize_contact(data,FIELDS)
    return result
