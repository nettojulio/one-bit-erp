from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
import time
from unittest.mock import patch
from uuid import uuid4

import psycopg

from tests.support.database import DatabaseTestCase
from erp.core.identity import AccessDenied,GoogleIdentity
from erp.core.validation import today
from erp.modules.purchases.service import PurchaseService,PurchaseError


class PurchaseIntegrationTests(DatabaseTestCase):
    def setUp(self):
        self.purchases = PurchaseService(self.database,[self.email])
        tag = uuid4().hex
        self.supplier = self.service.save(self.identity,"suppliers",dict(name="Fornecedor "+tag,email="",phone="",active=True))
        self.category = self.service.save(self.identity,"categories",dict(name="Categoria "+tag,active=True))
        self.location = self.service.save(self.identity,"stock_locations",dict(name="Local "+tag,active=True))
        self.products = [self.service.save(self.identity,"products",dict(
            name=f"Peça {tag} {number}",sku=f"{tag}-{number}",category_id=self.category["id"],
            sale_price="20.00",minimum_stock=0,active=True,
        )) for number in range(2)]

    def lines(self,quantity=3):
        return [dict(product_id=self.products[0]["id"],location_id=self.location["id"],quantity=quantity,unit_cost="12.50")]

    def draft(self,lines=None,key=None):
        return self.purchases.create(self.identity,self.supplier["id"],today(),today(),lines or self.lines(),key or uuid4())

    def receive(self,purchase):
        return self.purchases.receive(self.identity,purchase["id"],today(),uuid4())

    def position(self,product=None):
        return next((row for row in self.inventory.stock(self.identity)
                     if row["product_id"] == (product or self.products[0])["id"]),None)

    def test_00_empty_pages(self):
        ui = self.app().run()
        for area in ("Compras","Estoque","Contas a pagar"):
            ui.button_group(key="module").set_value(area).run()
            self.assertFalse(ui.exception)
            self.assertTrue(ui.info)

    def test_draft_receipt_idempotency_snapshots_and_exact_amount(self):
        key = uuid4()
        lines = self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_cost="15.00")]
        draft = self.draft(lines,key)
        self.assertEqual(draft["total"],Decimal("67.50"))
        self.assertIsNone(self.position())
        self.assertIsNone(self.purchases.detail(self.identity,draft["id"])["title"])
        self.assertEqual(self.draft(lines,key)["id"],draft["id"])
        self.assertEqual(self.draft(list(reversed(lines)),key)["id"],draft["id"])
        with self.assertRaises(PurchaseError):
            self.draft(self.lines(4),key)
        old_name = self.products[0]["name"]
        row = self.products[0]
        self.service.save(self.identity,"products",dict(name="Nome alterado",sku=row["sku"],category_id=row["category_id"],
                          sale_price="25.00",minimum_stock=0,active=True),record_id=row["id"],expected_updated_at=row["updated_at"])
        receipt_key = uuid4()
        for request_key in (receipt_key,receipt_key,uuid4()):
            self.purchases.receive(self.identity,draft["id"],today(),request_key)
        detail = self.purchases.detail(self.identity,draft["id"])
        self.assertEqual(detail["items"][0]["product_name"],old_name)
        self.assertEqual(detail["title"]["amount"],Decimal("67.50"))
        self.assertEqual([row["action"] for row in detail["events"]],["CREATED","RECEIVED"])
        self.assertEqual(self.position()["quantity"],3)
        with self.database.transaction() as connection:
            count = connection.execute("SELECT count(*) AS n FROM erp.stock_movements WHERE purchase_item_id=ANY(%s)",([item["id"] for item in detail["items"]],)).fetchone()
            self.assertEqual(count["n"],2)

    def test_failure_after_stock_or_title_rolls_back_everything(self):
        purchase = self.draft()
        for method in ("_create_payable","_event"):
            with self.subTest(method=method),patch.object(self.purchases,method,side_effect=PurchaseError("falha simulada")):
                with self.assertRaises(PurchaseError):
                    self.receive(purchase)
            detail = self.purchases.detail(self.identity,purchase["id"])
            self.assertEqual(detail["purchase"]["status"],"DRAFT")
            self.assertIsNone(detail["title"])
            self.assertIsNone(self.position())
            self.assertEqual(len(detail["events"]),1)

    def test_cancel_draft_and_received_preserves_history(self):
        draft = self.draft()
        key = uuid4()
        for _ in range(2):
            self.purchases.cancel(self.identity,draft["id"],"Pedido incorreto",key)
        self.assertIsNone(self.position())
        self.assertEqual(len(self.purchases.detail(self.identity,draft["id"])["events"]),2)
        with self.assertRaises(PurchaseError):
            self.receive(draft)
        purchase = self.draft()
        self.receive(purchase)
        for _ in range(2):
            self.purchases.cancel(self.identity,purchase["id"],"Recebimento indevido",uuid4())
        detail = self.purchases.detail(self.identity,purchase["id"])
        self.assertEqual(self.position()["quantity"],0)
        self.assertEqual(detail["title"]["status"],"CANCELLED")
        self.assertIsNotNone(detail["purchase"]["received_at"])
        self.assertEqual(len(detail["events"]),3)
        with self.database.transaction() as connection:
            movement = connection.execute("SELECT sum(quantity) AS net,count(*) AS n FROM erp.stock_movements WHERE purchase_item_id=%s",(detail["items"][0]["id"],)).fetchone()
            self.assertEqual(movement,{"net":0,"n":2})

    def test_reserved_stock_prevents_partial_cancellation(self):
        lines = self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_cost="10.00")]
        purchase = self.draft(lines)
        self.receive(purchase)
        with self.admin() as admin:
            # Simula reserva futura de montagem, sem reduzir saldo físico.
            admin.execute("UPDATE erp.stock_positions SET reserved=quantity WHERE product_id=%s",(self.products[1]["id"],))
        with self.assertRaises(PurchaseError):
            self.purchases.cancel(self.identity,purchase["id"],"Não pode reverter",uuid4())
        self.assertEqual(self.position()["quantity"],3)
        self.assertEqual(self.position(self.products[1])["quantity"],2)
        detail = self.purchases.detail(self.identity,purchase["id"])
        self.assertEqual(detail["purchase"]["status"],"RECEIVED")
        self.assertEqual(detail["title"]["status"],"OPEN")
        self.assertEqual(len(detail["events"]),2)

    def test_settled_title_blocks_cancellation(self):
        purchase = self.draft()
        self.receive(purchase)
        with self.admin() as admin:
            # Fixture de uma liquidação futura; não é um serviço financeiro implementado.
            admin.execute("UPDATE erp.financial_titles SET status='SETTLED' WHERE purchase_id=%s",(purchase["id"],))
        with self.assertRaises(PurchaseError):
            self.purchases.cancel(self.identity,purchase["id"],"Título já pago",uuid4())
        self.assertEqual(self.position()["quantity"],3)

    def test_failure_at_cancel_event_rolls_back_reversals_and_title(self):
        purchase = self.draft()
        self.receive(purchase)
        with patch.object(self.purchases,"_event",side_effect=PurchaseError("falha simulada")):
            with self.assertRaises(PurchaseError):
                self.purchases.cancel(self.identity,purchase["id"],"Cancelar com falha",uuid4())
        detail = self.purchases.detail(self.identity,purchase["id"])
        self.assertEqual(detail["purchase"]["status"],"RECEIVED")
        self.assertEqual(detail["title"]["status"],"OPEN")
        self.assertEqual(self.position()["quantity"],3)
        with self.database.transaction() as connection:
            row = connection.execute("SELECT count(*) AS n FROM erp.stock_movements WHERE purchase_item_id=%s",(detail["items"][0]["id"],)).fetchone()
            self.assertEqual(row["n"],1)

    def test_inactive_resources_and_unauthorized_calls(self):
        purchase = self.draft()
        row = self.products[0]
        self.service.save(self.identity,"products",dict(name=row["name"],sku=row["sku"],category_id=row["category_id"],
                          sale_price=str(row["sale_price"]),minimum_stock=0,active=False),record_id=row["id"],expected_updated_at=row["updated_at"])
        with self.assertRaises(PurchaseError):
            self.draft()
        with self.assertRaises(PurchaseError):
            self.receive(purchase)
        with self.assertRaises(AccessDenied):
            self.purchases.receive(None,purchase["id"],today(),uuid4())
        self.assertIsNone(self.position())

    def test_concurrent_receipts_same_purchase_once_and_distinct_additive(self):
        second = GoogleIdentity("second-"+uuid4().hex,"second@example.invalid","Segundo",time.time()+600)
        service = PurchaseService(self.database,[self.email,second.email])
        service.list(second)
        purchase = self.draft()
        barrier = Barrier(2)
        def receive_as(identity,purchase_id):
            barrier.wait(timeout=5)
            return service.receive(identity,purchase_id,today(),uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(receive_as,actor,purchase["id"]) for actor in (self.identity,second)]
            self.assertEqual([future.result(timeout=15)["status"] for future in futures],["RECEIVED","RECEIVED"])
        self.assertEqual(self.position()["quantity"],3)
        self.assertEqual(len(service.detail(self.identity,purchase["id"])["events"]),2)
        p1,p2 = self.draft(self.lines(5)),self.draft(self.lines(7))
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(receive_as,actor,p["id"]) for actor,p in ((self.identity,p1),(second,p2))]
            for future in futures:
                future.result(timeout=15)
        self.assertEqual(self.position()["quantity"],15)
        with self.database.transaction() as connection:
            ledger = connection.execute("SELECT sum(quantity) AS total FROM erp.stock_movements WHERE product_id=%s",(self.products[0]["id"],)).fetchone()
            self.assertEqual(ledger["total"],15)

    def test_concurrent_multiple_positions_in_opposite_input_order(self):
        lines = self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_cost="1.00")]
        p1,p2 = self.draft(lines),self.draft(list(reversed(lines)))
        other = GoogleIdentity("multi-"+uuid4().hex,"multi@example.invalid","Outro",time.time()+600)
        service = PurchaseService(self.database,[self.email,other.email])
        service.list(other)
        barrier = Barrier(2)
        def receive_as(identity,purchase_id):
            barrier.wait(timeout=5)
            return service.receive(identity,purchase_id,today(),uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(receive_as,actor,p["id"]) for actor,p in ((self.identity,p1),(other,p2))]
            for future in futures:
                future.result(timeout=15)
        self.assertEqual(self.position()["quantity"],6)
        self.assertEqual(self.position(self.products[1])["quantity"],4)

    def test_transaction_history_permissions_and_referenced_catalog(self):
        purchase = self.draft()
        self.receive(purchase)
        for statement in ("DELETE FROM erp.purchases","DELETE FROM erp.stock_movements", "DELETE FROM erp.financial_titles",
                          "UPDATE erp.purchase_items SET unit_cost=1","DELETE FROM erp.purchase_events"):
            with self.subTest(statement=statement),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with self.database.transaction() as connection:
                    connection.execute(statement)
        with self.assertRaises(PurchaseError):
            row = self.products[0]
            self.service.delete(self.identity,"products",row["id"],row["updated_at"])

    def test_ui_purchase_receipt_stock_payable_and_cancel(self):
        ui = self.app().run()
        ui.button_group(key="module").set_value("Compras").run()
        self.assertFalse(ui.exception)
        ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
        ui.selectbox(key="purchase_supplier").set_value(self.supplier["id"])
        ui.selectbox(key="line_product").set_value(self.products[0]["id"])
        ui.selectbox(key="line_location").set_value(self.location["id"])
        ui.number_input(key="line_quantity").set_value(2)
        ui.text_input(key="line_cost").set_value("9,50")
        ui.button(key="purchase_add_line").click().run()
        self.assertFalse(ui.exception)
        original_key = ui.session_state["purchase_creation_key"]
        ui.button(key="purchase_clear_draft").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.session_state["purchase_lines"],[])
        self.assertNotEqual(ui.session_state["purchase_creation_key"],original_key)
        ui.button(key="purchase_add_line").click().run()
        ui.button(key="purchase_save_draft").click().run()
        self.assertFalse(ui.exception)
        purchase_id = ui.session_state["purchase_selected"]
        ui.checkbox(key=f"receipt_confirm_{purchase_id}").check()
        ui.button(key=f"receipt_submit_{purchase_id}").click().run()
        self.assertFalse(ui.exception)
        detail = self.purchases.detail(self.identity,purchase_id)
        self.assertEqual(detail["title"]["amount"],Decimal("19.00"))
        self.assertEqual(self.position()["quantity"],2)
        for area in ("Estoque","Contas a pagar","Compras"):
            ui.button_group(key="module").set_value(area).run()
            self.assertFalse(ui.exception)
        ui.text_area(key=f"cancel_reason_{purchase_id}").set_value("Cancelar pelo formulário")
        ui.checkbox(key=f"cancel_confirm_{purchase_id}").check().run()
        ui.button(key=f"cancel_submit_{purchase_id}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.purchases.detail(self.identity,purchase_id)["title"]["status"],"CANCELLED")
        self.assertEqual(self.position()["quantity"],0)
