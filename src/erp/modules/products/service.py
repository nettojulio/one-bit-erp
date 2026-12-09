"""Serviço de produtos, com autorização e auditoria compartilhadas."""

from erp.core.catalog import CatalogService
from erp.modules.products.rules import FIELDS,normalize
from erp.core.catalog import CatalogError


class ProductService(CatalogService):
    entity = "products"
    fields = FIELDS
    normalize = staticmethod(normalize)

    def validate_references(self,connection,values,before):
        category = connection.execute("SELECT active FROM erp.categories WHERE id=%s FOR SHARE", (values["category_id"],)).fetchone()
        if not category or (not category["active"] and (before is None or before["category_id"] != values["category_id"])):
            raise CatalogError("Escolha uma categoria ativa para o produto.")
