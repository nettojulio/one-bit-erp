from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import psycopg

from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures
from erp.core.identity import AccessDenied
from erp.core.validation import today
from erp.modules.sales.rules import normalize_service_fee
from erp.core.authorization import ServiceError
from erp.modules.assembly.service import AssemblyService


class AssemblyIntegrationTests(SalesFixtures,DatabaseTestCase):

    def setUp(self):
        SalesFixtures.setUp(self)
        self.assembly = AssemblyService(self.database,[self.email])

    def quote(self,lines=None,key=None):
        return self.sales.create(self.identity,self.customer["id"],today(),today(),lines or self.lines(),key or uuid4(),kind="ASSEMBLY",service_fee="50.00")

    def order(self,sale):
        return self.sales.detail(self.identity,sale["id"])["assembly"]

    def start(self,order):
        return self.assembly.start(self.identity,order["id"],today(),uuid4())

    def complete(self,order):
        return self.assembly.complete(self.identity,order["id"],today(),"Compatibilidade, boot e funcionamento conferidos",uuid4())

    def test_00_empty_page(self):
        ui = self.app().run()
        ui.button_group(key="module").set_value("Montagem").run()
        self.assertFalse(ui.exception)
        self.assertTrue(ui.info)

    def test_full_flow_reserves_consumes_completes_and_delivers_once(self):
        self.seed_stock()
        key = uuid4()
        sale = self.quote(key=key)
        self.assertEqual(self.quote(key=key)["id"],sale["id"])
        with self.assertRaises(ServiceError):
            self.sales.create(self.identity,self.customer["id"],today(),today(),self.lines(),key,kind="ASSEMBLY",service_fee="51.00")
        self.assertIsNone(self.order(sale))
        self.assertEqual(sale["total"],Decimal("91.00"))
        for _ in range(2):
            self.confirm(sale)
        order = self.order(sale)
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,2))
        self.assertEqual(self.sales.detail(self.identity,sale["id"])["title"]["amount"],Decimal("91.00"))
        self.assertIn("Servico de montagem: R$ 50,00",self.sales.receipt(self.identity,sale["id"]))
        with self.assertRaises(ServiceError):
            self.sales.deliver(self.identity,sale["id"],today(),uuid4())
        with self.assertRaises(ServiceError):
            self.complete(order)
        for _ in range(2):
            self.start(order)
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(3,0))
        with self.assertRaises(ServiceError):
            self.sales.deliver(self.identity,sale["id"],today(),uuid4())
        for _ in range(2):
            self.complete(order)
            self.sales.deliver(self.identity,sale["id"],today(),uuid4())
        self.start(order)  # Retry tardio preserva o estado concluído.
        detail = self.assembly.detail(self.identity,order["id"])
        self.assertEqual(detail["order"]["status"],"COMPLETED")
        self.assertEqual([r["action"] for r in detail["events"]],["OPENED","STARTED","COMPLETED"])
        self.assertTrue(all(r["actor_id"] == sale["created_by"] for r in detail["events"]))
        with self.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT count(*) AS n FROM erp.stock_movements WHERE sale_item_id=%s",(detail["items"][0]["sale_item_id"],)).fetchone()["n"],1)
            self.assertEqual(connection.execute("SELECT count(*) AS n FROM erp.financial_titles WHERE sale_id=%s",(sale["id"],)).fetchone()["n"],1)
        with self.assertRaises(ServiceError):
            self.sales.cancel(self.identity,sale["id"],"Entrega feita",uuid4(),components_returned=True)

    def test_pending_cancel_releases_reservation_and_title(self):
        self.seed_stock()
        sale = self.quote()
        self.confirm(sale)
        order = self.order(sale)
        for _ in range(2):
            self.sales.cancel(self.identity,sale["id"],"Pedido recusado",uuid4())
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,0))
        self.assertEqual(self.order(sale)["status"],"CANCELLED")
        self.assertEqual(self.assembly.detail(self.identity,order["id"])["items"][0]["status"],"RELEASED")
        self.assertEqual(self.sales.detail(self.identity,sale["id"])["title"]["status"],"CANCELLED")
        with self.assertRaises(ServiceError):
            self.start(order)

    def test_started_and_completed_cancel_require_restitution(self):
        self.seed_stock(10)
        for completed in (False,True):
            with self.subTest(completed=completed):
                sale = self.quote()
                self.confirm(sale)
                order = self.order(sale)
                self.start(order)
                if completed:
                    self.complete(order)
                with self.assertRaises(ServiceError):
                    self.sales.cancel(self.identity,sale["id"],"Montagem desfeita",uuid4())
                self.assertEqual(self.position()["quantity"],8)
                for _ in range(2):
                    self.sales.cancel(self.identity,sale["id"],"Montagem desfeita",uuid4(),components_returned=True)
                self.assertEqual(self.position()["quantity"],10)
                detail = self.assembly.detail(self.identity,order["id"])
                self.assertEqual(detail["items"][0]["status"],"RETURNED")
                self.assertIsNotNone(detail["order"]["started_at"])
                with self.database.transaction() as connection:
                    self.assertEqual(connection.execute("SELECT count(*) AS n,sum(quantity) AS net FROM erp.stock_movements WHERE sale_item_id=%s",
                                                       (detail["items"][0]["sale_item_id"],)).fetchone(),{"n":2,"net":0})

    def test_rollback_confirm_start_complete_and_cancel(self):
        self.seed_stock()
        sale = self.quote()
        for method in ("_create_receivable","_event"):
            with patch.object(self.sales,method,side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
                self.confirm(sale)
            self.assertIsNone(self.order(sale))
            self.assertEqual(self.position()["reserved"],0)
            self.assertIsNone(self.sales.detail(self.identity,sale["id"])["title"])
        self.confirm(sale)
        order = self.order(sale)
        with patch.object(self.assembly,"_event",side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
            self.start(order)
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,2))
        self.assertEqual(self.order(sale)["status"],"OPEN")
        self.start(order)
        with patch.object(self.assembly,"_event",side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
            self.complete(order)
        self.assertEqual(self.order(sale)["status"],"IN_PROGRESS")
        with patch.object(self.sales,"_event",side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
            self.sales.cancel(self.identity,sale["id"],"Falha ao cancelar",uuid4(),components_returned=True)
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(3,0))
        self.assertEqual(self.order(sale)["status"],"IN_PROGRESS")
        self.assertEqual(self.sales.detail(self.identity,sale["id"])["title"]["status"],"OPEN")

    def test_insufficient_component_no_partial_reservation(self):
        self.seed_stock()
        sale = self.quote(self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=1,unit_price="1.00")])
        with self.assertRaises(ServiceError):
            self.confirm(sale)
        self.assertEqual(self.position()["reserved"],0)
        self.assertIsNone(self.position(self.products[1]))
        self.assertIsNone(self.order(sale))
        self.assertIsNone(self.sales.detail(self.identity,sale["id"])["title"])

    def test_direct_sale_and_purchase_cancel_respect_reservations(self):
        purchase = self.seed_stock(2)
        sale = self.quote()
        self.confirm(sale)
        direct = self.sales.create(self.identity,self.customer["id"],today(),today(),self.lines(),uuid4())
        with self.assertRaises(ServiceError):
            self.confirm(direct)
        with self.assertRaises(ServiceError):
            self.purchases.cancel(self.identity,purchase["id"],"Compra reservada",uuid4())
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(2,2))

    def test_competition_for_last_units_and_same_order_start(self):
        self.seed_stock(2)
        sale = self.quote()
        direct = self.sales.create(self.identity,self.customer["id"],today(),today(),self.lines(),uuid4())
        other,service = self.other_actor()
        barrier = Barrier(2)
        def confirm(identity,quote):
            barrier.wait(timeout=5)
            try:
                return service.confirm(identity,quote["id"],today(),uuid4())
            except ServiceError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(confirm,actor,quote) for actor,quote in ((self.identity,sale),(other,direct))]
            results = [f.result(timeout=15) for f in futures]
        self.assertEqual(sum(row is not None for row in results),1)
        winner = sale if results[0] else direct
        self.sales.cancel(self.identity,winner["id"],"Liberar para teste",uuid4())
        sale = self.quote()
        self.confirm(sale)
        order = self.order(sale)
        assembly = AssemblyService(self.database,[self.email,other.email])
        barrier = Barrier(2)
        def start(actor):
            barrier.wait(timeout=5)
            return assembly.start(actor,order["id"],today(),uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(start,actor) for actor in (self.identity,other)]
            self.assertTrue(all(f.result(timeout=15)["status"] == "IN_PROGRESS" for f in futures))
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(0,0))

    def test_two_assemblies_cannot_overreserve_multiple_positions(self):
        self.seed_stock(2,2)
        lines = self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_price="1.00")]
        sales = [self.quote(lines),self.quote(list(reversed(lines)))]
        other,service = self.other_actor()
        barrier = Barrier(2)
        def reserve(actor,sale):
            barrier.wait(timeout=5)
            try:
                return service.confirm(actor,sale["id"],today(),uuid4())
            except ServiceError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(reserve,actor,sale) for actor,sale in zip((self.identity,other),sales)]
            self.assertEqual(sum(f.result(timeout=15) is not None for f in futures),1)
        for product in self.products:
            self.assertEqual((self.position(product)["quantity"],self.position(product)["reserved"]),(2,2))
        with self.database.transaction() as connection:
            for product in self.products:
                reserved = connection.execute("SELECT coalesce(sum(quantity),0) AS n FROM erp.stock_reservations WHERE product_id=%s AND status='ACTIVE'",(product["id"],)).fetchone()["n"]
                self.assertEqual(reserved,self.position(product)["reserved"])

    def test_start_competes_with_cancel_without_partial_effects(self):
        self.seed_stock()
        sale = self.quote()
        self.confirm(sale)
        order = self.order(sale)
        other,sales = self.other_actor()
        barrier = Barrier(2)
        def run(operation):
            barrier.wait(timeout=5)
            try:
                return operation()
            except ServiceError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run,operation) for operation in (
                lambda:self.start(order),
                lambda:sales.cancel(other,sale["id"],"Cancelamento concorrente",uuid4(),components_returned=True),
            )]
            for future in futures:
                future.result(timeout=15)
        self.assertEqual(self.order(sale)["status"],"CANCELLED")
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,0))
        self.assertEqual(self.sales.detail(self.identity,sale["id"])["title"]["status"],"CANCELLED")
        with self.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT sum(quantity) AS n FROM erp.stock_movements WHERE product_id=%s",(self.products[0]["id"],)).fetchone()["n"],5)

    def test_ui_cancel_requires_restitution(self):
        self.seed_stock()
        sale = self.quote()
        self.confirm(sale)
        self.start(self.order(sale))
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        ui.selectbox(key="sale_selected").set_value(sale["id"]).run()
        ui.text_area(key=f"sale_cancel_reason_{sale['id']}").set_value("Montagem desfeita pelo formulário")
        ui.checkbox(key=f"sale_cancel_consent_{sale['id']}").check().run()
        ui.button(key=f"sale_cancel_submit_{sale['id']}").click().run()
        self.assertTrue(ui.error)
        self.assertEqual(self.position()["quantity"],3)
        ui.checkbox(key=f"sale_components_returned_{sale['id']}").check()
        ui.button(key=f"sale_cancel_submit_{sale['id']}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,0))
        self.assertEqual(self.order(sale)["status"],"CANCELLED")

    def test_dates_access_fees_and_paid_title(self):
        self.seed_stock()
        sale = self.quote()
        self.confirm(sale)
        order = self.order(sale)
        with self.assertRaises(AccessDenied):
            self.assembly.start(None,order["id"],today(),uuid4())
        with self.assertRaises(AccessDenied):
            self.assembly.detail(None,order["id"])
        with self.assertRaises(ServiceError):
            self.assembly.start(self.identity,order["id"],today()-timedelta(days=1),uuid4())
        self.start(order)
        with self.assertRaises(ServiceError):
            self.assembly.complete(self.identity,order["id"],today(),"",uuid4())
        with self.admin() as admin:
            admin.execute("UPDATE erp.financial_titles SET status='SETTLED' WHERE sale_id=%s",(sale["id"],))
        with self.assertRaises(ServiceError):
            self.sales.cancel(self.identity,sale["id"],"Título recebido",uuid4(),components_returned=True)
        for kind,value in (("ASSEMBLY","0"),("ASSEMBLY","NaN"),("ASSEMBLY","1.001"),("OTHER","1"),("COMPONENTS","1")):
            with self.subTest(kind=kind,value=value),self.assertRaises(ServiceError):
                normalize_service_fee(kind,value)
        self.assertEqual(normalize_service_fee("ASSEMBLY","12,50"),Decimal("12.50"))

    def test_permissions_and_reservations_match_sale(self):
        self.seed_stock()
        sale = self.quote()
        self.confirm(sale)
        for table in ("assembly_orders","stock_reservations","assembly_events"):
            with self.subTest(table=table),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with self.database.transaction() as connection:
                    connection.execute("DELETE FROM erp."+table)
        other = self.quote()
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            with self.admin() as admin:
                admin.execute("UPDATE erp.stock_reservations SET quantity=quantity+1 WHERE assembly_id=%s",(self.order(sale)["id"],))
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            with self.admin() as admin:
                admin.execute("UPDATE erp.stock_reservations SET sale_id=%s WHERE assembly_id=%s",(other["id"],self.order(sale)["id"]))

    def test_ui_quote_reserve_start_complete_delivery(self):
        self.seed_stock()
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
        ui.selectbox(key="sale_kind").set_value("ASSEMBLY").run()
        ui.selectbox(key="sale_customer").set_value(self.customer["id"])
        ui.text_input(key="sale_service_fee").set_value("50,00")
        ui.selectbox(key="sale_line_product").set_value(self.products[0]["id"]).run()
        ui.selectbox(key="sale_line_location").set_value(self.location["id"])
        ui.number_input(key="sale_line_quantity").set_value(2)
        ui.button(key="sale_add_line").click().run()
        ui.button(key="sale_save_quote").click().run()
        self.assertFalse(ui.exception)
        sale_id = ui.session_state["sale_selected"]
        ui.checkbox(key=f"sale_confirm_consent_{sale_id}").check()
        ui.button(key=f"sale_confirm_submit_{sale_id}").click().run()
        self.assertFalse(ui.exception)
        order = self.order({"id":sale_id})
        self.assertEqual(self.position()["reserved"],2)
        self.assertFalse(any(button.key == f"sale_delivery_submit_{sale_id}" for button in ui.button))
        ui.button_group(key="module").set_value("Montagem").run()
        ui.selectbox(key="assembly_selected").set_value(order["id"]).run()
        ui.button(key=f"assembly_start_submit_{order['id']}").click().run()
        self.assertTrue(ui.error)
        ui.checkbox(key=f"assembly_start_consent_{order['id']}").check()
        ui.button(key=f"assembly_start_submit_{order['id']}").click().run()
        self.assertFalse(ui.exception)
        ui.text_area(key=f"assembly_notes_{order['id']}").set_value("Compatibilidade, boot e funcionamento conferidos")
        ui.checkbox(key=f"assembly_complete_consent_{order['id']}").check()
        ui.button(key=f"assembly_complete_submit_{order['id']}").click().run()
        self.assertFalse(ui.exception)
        ui.button_group(key="module").set_value("Vendas").run()
        ui.selectbox(key="sale_selected").set_value(sale_id).run()
        ui.checkbox(key=f"sale_delivery_consent_{sale_id}").check()
        ui.button(key=f"sale_delivery_submit_{sale_id}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.sales.detail(self.identity,sale_id)["sale"]["status"],"DELIVERED")
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(3,0))
