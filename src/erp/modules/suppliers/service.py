"""Serviço de fornecedores, com autorização e auditoria compartilhadas."""

from erp.core.catalog import CatalogService
from erp.modules.suppliers.rules import FIELDS,normalize


class SupplierService(CatalogService):
    entity = "suppliers"
    fields = FIELDS
    normalize = staticmethod(normalize)
