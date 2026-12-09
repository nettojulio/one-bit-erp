"""Serviço de clientes, com autorização e auditoria compartilhadas."""

from erp.core.catalog import CatalogService
from erp.modules.customers.rules import FIELDS,normalize


class CustomerService(CatalogService):
    entity = "customers"
    fields = FIELDS
    normalize = staticmethod(normalize)
