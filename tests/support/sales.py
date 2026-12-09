"""Fixtures comerciais compartilhadas, sem dependência entre classes de teste."""

import time
from uuid import uuid4

from erp.core.identity import GoogleIdentity
from erp.core.validation import today
from erp.modules.sales.service import SaleService
from erp.modules.purchases.service import PurchaseService


class SalesFixtures:
    def setUp(self):
        self.sales = SaleService(self.database,[self.email])
        self.purchases = PurchaseService(self.database,[self.email])
        tag = uuid4().hex
        self.customer = self.service.save(self.identity,"customers",dict(name="Cliente "+tag,email="",phone="",active=True))
        self.supplier = self.service.save(self.identity,"suppliers",dict(name="Fornecedor "+tag,email="",phone="",active=True))
        category = self.service.save(self.identity,"categories",dict(name="Categoria "+tag,active=True))
        self.location = self.service.save(self.identity,"stock_locations",dict(name="Local "+tag,active=True))
        self.products = [self.service.save(self.identity,"products",dict(
            name=f"Peça {tag} {index}",sku=f"{tag}-{index}",category_id=category["id"],
            sale_price="20.50",minimum_stock=0,active=True,
        )) for index in range(2)]


    def lines(self,quantity=2):
        return [dict(product_id=self.products[0]["id"],location_id=self.location["id"],quantity=quantity,unit_price="20.50")]


    def quote(self,lines=None,key=None):
        return self.sales.create(self.identity,self.customer["id"],today(),today(),lines or self.lines(),key or uuid4())


    def seed_stock(self,quantity=5,second_quantity=0):
        items = [dict(product_id=self.products[0]["id"],location_id=self.location["id"],quantity=quantity,unit_cost="10.00")]
        if second_quantity:
            items.append(dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=second_quantity,unit_cost="10.00"))
        purchase = self.purchases.create(self.identity,self.supplier["id"],today(),today(),items,uuid4())
        self.purchases.receive(self.identity,purchase["id"],today(),uuid4())
        return purchase


    def position(self,product=None):
        with self.database.transaction() as connection:
            return connection.execute("SELECT * FROM erp.stock_positions WHERE product_id=%s AND location_id=%s",
                                      ((product or self.products[0])["id"],self.location["id"])).fetchone()


    def confirm(self,sale):
        return self.sales.confirm(self.identity,sale["id"],today(),uuid4())


    def other_actor(self):
        tag = uuid4().hex
        other = GoogleIdentity(tag,tag+"@example.invalid","Outro",time.time()+600)
        service = SaleService(self.database,[self.email,other.email])
        service.list(other)
        return other,service
