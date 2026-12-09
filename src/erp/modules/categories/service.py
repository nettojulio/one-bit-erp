"""Serviço de categorias, com autorização e auditoria compartilhadas."""

from erp.core.catalog import CatalogService
from erp.modules.categories.rules import FIELDS,normalize


class CategoryService(CatalogService):
    entity = "categories"
    fields = FIELDS
    normalize = staticmethod(normalize)
