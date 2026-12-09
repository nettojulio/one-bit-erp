"""Registro dos serviços cadastrais independentes usados nas consultas entre áreas."""

from erp.core.catalog import CatalogError
from erp.modules.customers.service import CustomerService
from erp.modules.suppliers.service import SupplierService
from erp.modules.categories.service import CategoryService
from erp.modules.stock_locations.service import StockLocationService
from erp.modules.products.service import ProductService


class CatalogRegistry:
    def __init__(self,database,allowed_emails):
        self.services = {
            "customers":CustomerService(database,allowed_emails),
            "suppliers":SupplierService(database,allowed_emails),
            "categories":CategoryService(database,allowed_emails),
            "stock_locations":StockLocationService(database,allowed_emails),
            "products":ProductService(database,allowed_emails),
        }

    def for_entity(self,entity):
        if entity not in self.services:
            raise CatalogError("Tipo de cadastro inválido.")
        return self.services[entity]

    def list(self,identity,entity,search="",*,active_only=False):
        return self.for_entity(entity).list(identity,search,active_only=active_only)

    def save(self,identity,entity,data,**kwargs):
        return self.for_entity(entity).save(identity,data,**kwargs)

    def delete(self,identity,entity,record_id,expected_updated_at):
        return self.for_entity(entity).delete(identity,record_id,expected_updated_at)
