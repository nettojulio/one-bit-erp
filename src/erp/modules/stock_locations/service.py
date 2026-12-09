"""Serviço de locais de estoque, com autorização e auditoria compartilhadas."""

from erp.core.catalog import CatalogService
from erp.modules.stock_locations.rules import FIELDS,normalize


class StockLocationService(CatalogService):
    entity = "stock_locations"
    fields = FIELDS
    normalize = staticmethod(normalize)
