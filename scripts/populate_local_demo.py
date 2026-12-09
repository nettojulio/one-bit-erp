"""Povoamento fictício local explícito, retomável e sem apagar registros."""

import argparse
from datetime import date, timedelta
import json
import time
import tomllib
from uuid import NAMESPACE_URL, uuid5

from psycopg.conninfo import conninfo_to_dict

from erp.core.database import Database
from erp.core.identity import GoogleIdentity
from erp.core.settings import ROOT, database_url
from erp.core.validation import today
from erp.modules.catalogs import CatalogRegistry
from erp.modules.purchases.service import PurchaseService
from erp.modules.sales.service import SaleService
from erp.modules.assembly.service import AssemblyService
from erp.modules.inventory.service import InventoryService
from erp.modules.finance.service import FinanceService


MANIFEST = ROOT / "docs/evidence/LOCAL_DEMO_DATA.json"
DEMO_EMAIL = "local-demo@example.invalid"


def local_context():
    secrets_path = ROOT / ".streamlit/secrets.toml"
    settings = tomllib.loads(secrets_path.read_text()) if secrets_path.exists() else {}
    url = database_url(settings)
    config = conninfo_to_dict(url)
    if config.get("host") not in {"127.0.0.1", "localhost", "::1"} or config.get("dbname") != "sit_erp":
        raise ValueError("Demonstração permitida somente no banco sit_erp local.")
    # Autor técnico fictício do povoamento; não representa uma autenticação Google.
    # A lista de acesso do Streamlit e suas credenciais permanecem intocadas.
    identity = GoogleIdentity("local-demo-v1", DEMO_EMAIL, "Demonstração local · dados fictícios", time.time()+7200)
    return Database(url), identity, url


def operation(label):
    return uuid5(NAMESPACE_URL, "sit-erp/local-demo/v1/"+label)


class DemoPopulation:
    def __init__(self):
        self.database, self.identity, _ = local_context()
        allowed = [DEMO_EMAIL]
        self.catalog = CatalogRegistry(self.database, allowed)
        self.purchases = PurchaseService(self.database, allowed)
        self.sales = SaleService(self.database, allowed)
        self.assembly = AssemblyService(self.database, allowed)
        self.inventory = InventoryService(self.database, allowed)
        self.finance = FinanceService(self.database, allowed)
        self.manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {
            "version": 1, "base_date": str(today()), "fictional": True, "steps": {}, "complete": False,
        }
        self.day = date.fromisoformat(self.manifest["base_date"])

    def on(self, offset=0):
        return self.day+timedelta(days=offset)

    def step(self, label, action):
        if label not in self.manifest["steps"]:
            result = action()
            self.manifest["steps"][label] = {"id": result["id"]}
            self.save()
        return self.manifest["steps"][label]["id"]

    def save(self):
        temporary = MANIFEST.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.manifest, ensure_ascii=False, indent=2)+"\n")
        temporary.replace(MANIFEST)

    def register(self, entity, label, **values):
        return self.step(entity+"/"+label, lambda: self.catalog.save(self.identity, entity, values))

    def purchase(self, label, items, *, supplier=0, due=10, received=True, cancelled=False):
        identifier = self.step("purchase/"+label, lambda: self.purchases.create(
            self.identity, self.suppliers[supplier], self.on(-12), self.on(due), items, operation(label+"/purchase")))
        if received:
            self.step("receive/"+label, lambda: self.purchases.receive(self.identity, identifier, self.on(-10), operation(label+"/receive")))
        if cancelled:
            self.step("cancel-purchase/"+label, lambda: self.purchases.cancel(
                self.identity, identifier, "Demonstração: pedido cancelado e histórico preservado", operation(label+"/cancel")))
        return identifier

    def sale(self, label, indices, *, customer=0, due=7, kind="COMPONENTS", stage="CONFIRMED", cancel=False):
        items = [dict(product_id=self.products[index],location_id=self.locations[0],quantity=1,
                      unit_price=self.prices[index]) for index in indices]
        identifier = self.step("sale/"+label, lambda: self.sales.create(
            self.identity, self.customers[customer], self.on(-7), self.on(due), items, operation(label+"/sale"),
            kind=kind, service_fee="180.00" if kind == "ASSEMBLY" else "0.00"))
        if stage != "QUOTE":
            self.step("confirm/"+label, lambda: self.sales.confirm(self.identity,identifier,self.on(-5),operation(label+"/confirm")))
        if kind == "ASSEMBLY" and stage != "QUOTE":
            order = self.sales.detail(self.identity,identifier)["assembly"]["id"]
            if stage in {"IN_PROGRESS", "COMPLETED", "DELIVERED"}:
                self.step("start/"+label, lambda: self.assembly.start(self.identity,order,self.on(-3),operation(label+"/start")))
            if stage in {"COMPLETED", "DELIVERED"}:
                self.step("complete/"+label, lambda: self.assembly.complete(self.identity,order,self.on(-1),
                    "Demonstração: componentes conferidos, cabos organizados, inicialização e teste funcional aprovados.",operation(label+"/complete")))
        if stage == "DELIVERED":
            self.step("deliver/"+label, lambda: self.sales.deliver(self.identity,identifier,self.on(),operation(label+"/deliver")))
        if cancel:
            self.step("cancel-sale/"+label, lambda: self.sales.cancel(self.identity,identifier,
                "Demonstração: desistência fictícia, estoque e título revertidos",operation(label+"/cancel"),
                components_returned=stage in {"IN_PROGRESS", "COMPLETED"}))
        return identifier

    def settle(self, label, origin, identifier, *, offset=0, method="PIX", reverse=False):
        detail = (self.purchases if origin == "purchase" else self.sales).detail(self.identity,identifier)
        settlement = self.step("settle/"+label, lambda: self.finance.settle(self.identity,detail["title"]["id"],
            self.on(offset),method,operation(label+"/settle"),notes="Operação fictícia para demonstração local"))
        if reverse:
            self.step("reverse/"+label, lambda: self.finance.reverse(self.identity,settlement,self.on(),
                "Demonstração: correção do meio de pagamento e reabertura",operation(label+"/reverse")))

    def count(self, label, product, location, delta, correction=None):
        def apply():
            snapshot = self.inventory.position(self.identity,self.products[product],self.locations[location])
            return self.inventory.count(self.identity,snapshot["product_id"],snapshot["location_id"],
                snapshot["quantity"]+delta,"Demonstração local: "+label,snapshot["revision"],operation(label+"/count"),corrects_id=correction)
        return self.step("count/"+label,apply)

    def populate(self):
        categories = [self.register("categories",name,name="Demo · "+name,active=True) for name in
                      ("Processadores","Placas-mãe","Memórias","Armazenamento","Energia e gabinetes","Periféricos")]
        self.customers = [self.register("customers",name,name="Demo · "+name,email=f"cliente{index}@example.invalid",phone="",active=True)
                          for index,name in enumerate(("Ana Costa","Bruno Lima","Carla Souza","Daniel Alves","Escola Horizonte","Oficina Digital"))]
        self.suppliers = [self.register("suppliers",name,name="Demo · "+name,email=f"fornecedor{index}@example.invalid",phone="",active=True)
                          for index,name in enumerate(("Atlas Componentes","Aurora Distribuidora","Norte Periféricos","Horizonte Tecnologia"))]
        self.locations = [self.register("stock_locations",name,name="Demo · "+name,active=True)
                          for name in ("Almoxarifado A","Vitrine B","Bancada técnica")]
        definitions = [
            ("CPU-01","Processador 6 núcleos",0,"899.90","640.00"),
            ("MB-01","Placa-mãe AM4",1,"649.90","430.00"),
            ("RAM-16","Memória RAM 16 GB",2,"279.90","170.00"),
            ("SSD-1T","SSD NVMe 1 TB",3,"449.90","280.00"),
            ("PSU-650","Fonte 650 W",4,"399.90","250.00"),
            ("CASE-01","Gabinete ATX",4,"299.90","180.00"),
            ("MOUSE-01","Mouse óptico",5,"69.90","30.00"),
            ("KEY-01","Teclado mecânico",5,"229.90","130.00"),
            ("MON-24","Monitor 24 polegadas",5,"799.90","530.00"),
            ("GPU-08","Placa de vídeo 8 GB",1,"1799.90","1290.00"),
            ("COOL-01","Cooler para processador",4,"139.90","70.00"),
            ("USB-64","Pendrive 64 GB",3,"49.90","22.00"),
        ]
        self.prices = [item[3] for item in definitions]
        self.products = [self.register("products",sku,name="Demo · "+name,sku="DEMO-"+sku,
            category_id=categories[category],sale_price=price,minimum_stock=5,active=True)
            for sku,name,category,price,cost in definitions]
        # Casos inativos visíveis nos cadastros, sem afetar as referências ativas.
        for entity in ("customers","suppliers","categories","stock_locations"):
            values = dict(name="Demo · Arquivado · "+entity,active=False)
            if entity in {"customers","suppliers"}:
                values.update(email="",phone="")
            self.register(entity,"archived",**values)
        self.register("products","archived",name="Demo · Adaptador antigo",sku="DEMO-OLD-01",category_id=categories[5],
                      sale_price="19.90",minimum_stock=0,active=False)

        def lines(indices, quantity, location=0):
            return [dict(product_id=self.products[i],location_id=self.locations[location],quantity=quantity,unit_cost=definitions[i][4]) for i in indices]

        main = self.purchase("abastecimento-principal",lines(range(12),30),due=15)
        branch = self.purchase("abastecimento-vitrine",lines(range(12),8,1),supplier=1,due=-1)
        self.purchase("abastecimento-bancada",lines(range(4),6,2),supplier=3,due=10)
        self.purchase("pagar-vencido",lines([6],3),supplier=2,due=-3)
        pay_today = self.purchase("pagamento-hoje",lines([7],4),supplier=2,due=0)
        self.purchase("pagar-hoje-aberto",lines([11],4),due=0)
        self.purchase("pagar-futuro",lines([3],4,1),supplier=1,due=14)
        self.purchase("rascunho",lines([8],2),received=False)
        self.purchase("cancelada-rascunho",lines([11],2),received=False,cancelled=True)
        self.purchase("cancelada-recebida",lines([11],2,1),received=True,cancelled=True)
        self.settle("compra-principal", "purchase", main,offset=-8,method="TRANSFER")
        self.settle("compra-vitrine-estornada", "purchase", branch,offset=-4,reverse=True)
        self.settle("compra-hoje", "purchase", pay_today,method="PIX")

        self.sale("orcamento",[6,7],stage="QUOTE")
        confirmed = self.sale("venda-confirmada",[3],customer=1)
        delivered = self.sale("venda-entregue",[0],customer=2,stage="DELIVERED",due=-2)
        self.sale("receber-vencido",[6],customer=3,due=-1)
        self.sale("receber-hoje",[7],customer=4,due=0)
        self.sale("cancelada-orcamento",[8],stage="QUOTE",cancel=True)
        self.sale("cancelada-confirmada",[11],cancel=True)
        self.settle("venda-entregue", "sale", delivered,method="CARD")
        self.settle("venda-estornada", "sale", confirmed,offset=-2,method="CASH",reverse=True)
        for index,stage in enumerate(("CONFIRMED","IN_PROGRESS","COMPLETED","DELIVERED")):
            sale = self.sale("pc-"+stage.lower(),range(6),kind="ASSEMBLY",stage=stage,customer=index,due=10)
            if stage == "DELIVERED":
                self.settle("pc-entregue", "sale", sale,method="TRANSFER")
        self.sale("pc-cancelado-reservado",range(6),kind="ASSEMBLY",cancel=True,customer=4)
        self.sale("pc-cancelado-iniciado",range(6),kind="ASSEMBLY",stage="IN_PROGRESS",cancel=True,customer=5)
        first = self.count("sobras encontradas na vitrine",6,1,2)
        self.count("correção da contagem de sobras",6,1,-1,correction=first)
        self.count("conferência sem divergência",0,0,0)
        self.count("avaria identificada",11,0,-1)
        self.count("peças localizadas na bancada",6,2,12)
        self.manifest["complete"] = True
        self.save()
        print("Povoamento fictício concluído e mantido no banco local.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true",help="Gravar os dados fictícios no banco local")
    if not parser.parse_args().apply:
        parser.error("Informe --apply para autorizar explicitamente a gravação local.")
    DemoPopulation().populate()
