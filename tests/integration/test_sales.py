from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
import time
from unittest.mock import patch
from uuid import uuid4

import psycopg

from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures
from erp.core.identity import AccessDenied,GoogleIdentity
from erp.core.validation import today
from erp.modules.purchases.service import PurchaseService
from erp.modules.sales.service import SaleService,SaleError


class SaleIntegrationTests(SalesFixtures,DatabaseTestCase):







    def test_00_empty_pages(self):
        ui = self.app().run()
        for area in ("Vendas","Contas a receber"):
            ui.button_group(key="module").set_value(area).run()
            self.assertFalse(ui.exception)
            self.assertTrue(ui.info)

    def test_quote_confirm_delivery_idempotency_and_snapshots(self):
        self.seed_stock(5,5)
        lines = self.lines(3)+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_price="10.00")]
        key = uuid4()
        quote = self.quote(lines,key)
        self.assertEqual(quote["total"],Decimal("81.50"))
        self.assertEqual(self.quote(list(reversed(lines)),key)["id"],quote["id"])
        with self.assertRaises(SaleError):
            self.quote(self.lines(4),key)
        with self.assertRaises(SaleError):
            self.sales.receipt(self.identity,quote["id"])
        self.assertIsNone(self.sales.detail(self.identity,quote["id"])["title"])
        self.assertEqual(self.position()["quantity"],5)
        old_name = self.products[0]["name"]
        row = self.products[0]
        self.service.save(self.identity,"products",dict(name="Novo nome",sku=row["sku"],category_id=row["category_id"],
                          sale_price="99.00",minimum_stock=0,active=True),record_id=row["id"],expected_updated_at=row["updated_at"])
        for _ in range(2):
            self.confirm(quote)
        detail = self.sales.detail(self.identity,quote["id"])
        self.assertEqual(detail["items"][0]["product_name"],old_name)
        self.assertEqual(detail["title"]["amount"],Decimal("81.50"))
        self.assertEqual(detail["title"]["kind"],"RECEIVABLE")
        self.assertIsNone(detail["title"]["purchase_id"])
        self.assertEqual(self.position()["quantity"],2)
        receipt = self.sales.receipt(self.identity,quote["id"])
        self.assertIn("TOTAL: R$ 81,50",receipt)
        self.assertIn("SEM VALOR FISCAL",receipt)
        self.assertIn("NAO COMPROVA PAGAMENTO",receipt)
        for _ in range(2):
            self.sales.deliver(self.identity,quote["id"],today(),uuid4())
        self.confirm(quote)  # Retry tardio não volta o estado de entregue.
        detail = self.sales.detail(self.identity,quote["id"])
        self.assertEqual(detail["sale"]["status"],"DELIVERED")
        self.assertEqual([event["action"] for event in detail["events"]],["CREATED","CONFIRMED","DELIVERED"])
        self.assertEqual(self.position()["quantity"],2)
        with self.database.transaction() as connection:
            count = connection.execute("SELECT count(*) AS n FROM erp.stock_movements WHERE sale_item_id=ANY(%s)",([item["id"] for item in detail["items"]],)).fetchone()
            self.assertEqual(count["n"],2)

    def test_insufficient_item_or_reserved_stock_blocks_entire_sale(self):
        self.seed_stock(5)
        quote = self.quote(self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=1,unit_price="1.00")])
        with self.assertRaises(SaleError):
            self.confirm(quote)
        self.assertEqual(self.position()["quantity"],5)
        self.assertIsNone(self.position(self.products[1]))
        self.assertIsNone(self.sales.detail(self.identity,quote["id"])["title"])
        with self.admin() as admin:
            admin.execute("UPDATE erp.stock_positions SET reserved=4 WHERE product_id=%s",(self.products[0]["id"],))
        reserved_quote = self.quote()
        with self.assertRaises(SaleError):
            self.confirm(reserved_quote)
        self.assertEqual(self.position()["quantity"],5)

    def test_failures_after_stock_or_title_roll_back(self):
        self.seed_stock()
        quote = self.quote()
        for method in ("_create_receivable","_event"):
            with self.subTest(method=method),patch.object(self.sales,method,side_effect=SaleError("falha simulada")):
                with self.assertRaises(SaleError):
                    self.confirm(quote)
            detail = self.sales.detail(self.identity,quote["id"])
            self.assertEqual(detail["sale"]["status"],"QUOTE")
            self.assertIsNone(detail["title"])
            self.assertEqual(len(detail["events"]),1)
            self.assertEqual(self.position()["quantity"],5)

    def test_cancel_quote_and_confirmed_sale_reverses_once(self):
        self.seed_stock()
        quote = self.quote()
        self.sales.cancel(self.identity,quote["id"],"Orçamento recusado",uuid4())
        self.assertEqual(self.position()["quantity"],5)
        with self.assertRaises(SaleError):
            self.confirm(quote)
        quote = self.quote()
        self.confirm(quote)
        for _ in range(2):
            self.sales.cancel(self.identity,quote["id"],"Venda desfeita",uuid4())
        detail = self.sales.detail(self.identity,quote["id"])
        self.assertEqual(detail["sale"]["status"],"CANCELLED")
        self.assertEqual(detail["title"]["status"],"CANCELLED")
        self.assertEqual(self.position()["quantity"],5)
        self.assertEqual(len(detail["events"]),3)
        self.assertIn("CANCELADA",self.sales.receipt(self.identity,quote["id"]))
        with self.database.transaction() as connection:
            row = connection.execute("SELECT count(*) AS n,sum(quantity) AS net FROM erp.stock_movements WHERE sale_item_id=%s",(detail["items"][0]["id"],)).fetchone()
            self.assertEqual(row,{"n":2,"net":0})

    def test_failure_at_cancel_event_rolls_back_reversal(self):
        self.seed_stock()
        quote = self.quote()
        self.confirm(quote)
        with patch.object(self.sales,"_event",side_effect=SaleError("falha simulada")):
            with self.assertRaises(SaleError):
                self.sales.cancel(self.identity,quote["id"],"Cancelamento com falha",uuid4())
        detail = self.sales.detail(self.identity,quote["id"])
        self.assertEqual(detail["sale"]["status"],"CONFIRMED")
        self.assertEqual(detail["title"]["status"],"OPEN")
        self.assertEqual(self.position()["quantity"],3)

    def test_delivered_or_settled_sale_cannot_cancel(self):
        self.seed_stock(10)
        delivered = self.quote()
        with self.assertRaises(SaleError):
            self.sales.deliver(self.identity,delivered["id"],today(),uuid4())
        self.confirm(delivered)
        self.sales.deliver(self.identity,delivered["id"],today(),uuid4())
        with self.assertRaises(SaleError):
            self.sales.cancel(self.identity,delivered["id"],"Entrega já feita",uuid4())
        settled = self.quote()
        self.confirm(settled)
        with self.admin() as admin:
            admin.execute("UPDATE erp.financial_titles SET status='SETTLED' WHERE sale_id=%s",(settled["id"],))
        with self.assertRaises(SaleError):
            self.sales.cancel(self.identity,settled["id"],"Título já recebido",uuid4())
        self.assertEqual(self.position()["quantity"],6)

    def test_inactive_customer_and_unauthorized_user_denied(self):
        self.seed_stock()
        quote = self.quote()
        row = self.customer
        self.service.save(self.identity,"customers",dict(name=row["name"],email="",phone="",active=False),
                          record_id=row["id"],expected_updated_at=row["updated_at"])
        with self.assertRaises(SaleError):
            self.quote()
        with self.assertRaises(SaleError):
            self.confirm(quote)
        with self.assertRaises(AccessDenied):
            self.sales.confirm(None,quote["id"],today(),uuid4())
        with self.assertRaises(AccessDenied):
            self.sales.receipt(None,quote["id"])
        self.assertEqual(self.position()["quantity"],5)

    def test_two_sales_compete_for_last_units(self):
        self.seed_stock(2)
        q1,q2 = self.quote(),self.quote()
        other,service = self.other_actor()
        barrier = Barrier(2)
        def confirm_as(identity,sale_id):
            barrier.wait(timeout=5)
            try:
                return service.confirm(identity,sale_id,today(),uuid4())
            except SaleError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(confirm_as,identity,quote["id"]) for identity,quote in ((self.identity,q1),(other,q2))]
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(sum(row is not None for row in results),1)
        self.assertEqual(self.position()["quantity"],0)
        titles = [self.sales.detail(self.identity,quote["id"])["title"] for quote in (q1,q2)]
        self.assertEqual(sum(row is not None for row in titles),1)

    def test_concurrent_same_sale_and_multiple_positions(self):
        self.seed_stock(10,10)
        lines = self.lines()+[dict(product_id=self.products[1]["id"],location_id=self.location["id"],quantity=2,unit_price="1.00")]
        quote = self.quote(lines)
        other,service = self.other_actor()
        barrier = Barrier(2)
        def confirm_as(identity,sale_id):
            barrier.wait(timeout=5)
            return service.confirm(identity,sale_id,today(),uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(confirm_as,actor,quote["id"]) for actor in (self.identity,other)]
            for future in futures:
                self.assertEqual(future.result(timeout=15)["status"],"CONFIRMED")
        self.assertEqual(self.position()["quantity"],8)
        q1,q2 = self.quote(lines),self.quote(list(reversed(lines)))
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(confirm_as,actor,q["id"]) for actor,q in ((self.identity,q1),(other,q2))]
            for future in futures:
                future.result(timeout=15)
        self.assertEqual(self.position()["quantity"],4)
        self.assertEqual(self.position(self.products[1])["quantity"],4)

    def test_purchase_cancel_competes_with_sale_confirmation(self):
        purchase = self.seed_stock(3)
        quote = self.quote()
        other,sales = self.other_actor()
        barrier = Barrier(2)
        def run(operation):
            barrier.wait(timeout=5)
            try:
                return operation()
            except SaleError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run,operation) for operation in (
                lambda:self.purchases.cancel(self.identity,purchase["id"],"Cancelamento concorrente",uuid4()),
                lambda:sales.confirm(other,quote["id"],today(),uuid4()),
            )]
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(sum(row is not None for row in results),1)
        quantity = self.position()["quantity"]
        self.assertIn(quantity,(0,1))
        with self.database.transaction() as connection:
            ledger = connection.execute("SELECT sum(quantity) AS total FROM erp.stock_movements WHERE product_id=%s",(self.products[0]["id"],)).fetchone()
            self.assertEqual(ledger["total"],quantity)

    def test_permissions_and_exactly_one_financial_origin(self):
        purchase = self.seed_stock()
        quote = self.quote()
        for statement in ("DELETE FROM erp.sales","UPDATE erp.sale_items SET unit_price=1","DELETE FROM erp.sale_events"):
            with self.subTest(statement=statement),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with self.database.transaction() as connection:
                    connection.execute(statement)
        for purchase_id,sale_id in ((None,None),(purchase["id"],quote["id"])):
            with self.subTest(purchase_id=purchase_id,sale_id=sale_id),self.assertRaises(psycopg.errors.CheckViolation):
                with self.database.transaction() as connection:
                    connection.execute("INSERT INTO erp.financial_titles(purchase_id,sale_id,kind,amount,due_on,created_by) "
                                       "VALUES (%s,%s,'RECEIVABLE',1,%s,%s)",
                                       (purchase_id,sale_id,today(),quote["created_by"]))

    def test_ui_sale_confirm_receipt_receivables_and_deliver(self):
        self.seed_stock()
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        self.assertFalse(ui.exception)
        ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
        ui.selectbox(key="sale_customer").set_value(self.customer["id"])
        ui.selectbox(key="sale_line_product").set_value(self.products[0]["id"]).run()
        ui.selectbox(key="sale_line_location").set_value(self.location["id"])
        ui.number_input(key="sale_line_quantity").set_value(2)
        ui.text_input(key=f"sale_line_price_{self.products[0]['id']}").set_value("25,50")
        ui.button(key="sale_add_line").click().run()
        self.assertFalse(ui.exception)
        ui.button(key="sale_save_quote").click().run()
        self.assertFalse(ui.exception)
        sale_id = ui.session_state["sale_selected"]
        ui.button(key=f"sale_confirm_submit_{sale_id}").click().run()
        self.assertTrue(ui.error)
        self.assertIsNone(self.sales.detail(self.identity,sale_id)["title"])
        ui.checkbox(key=f"sale_confirm_consent_{sale_id}").check()
        ui.button(key=f"sale_confirm_submit_{sale_id}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.sales.detail(self.identity,sale_id)["title"]["amount"],Decimal("51.00"))
        self.assertIn("TOTAL: R$ 51,00",ui.code[0].value)
        for area in ("Estoque","Contas a receber","Vendas"):
            ui.button_group(key="module").set_value(area).run()
            self.assertFalse(ui.exception)
        ui.checkbox(key=f"sale_delivery_consent_{sale_id}").check()
        ui.button(key=f"sale_delivery_submit_{sale_id}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.sales.detail(self.identity,sale_id)["sale"]["status"],"DELIVERED")
        self.assertEqual(self.position()["quantity"],3)

    def test_ui_cancel_sale(self):
        self.seed_stock()
        quote = self.quote()
        self.confirm(quote)
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        ui.selectbox(key="sale_selected").set_value(quote["id"]).run()
        ui.text_area(key=f"sale_cancel_reason_{quote['id']}").set_value("Cancelar no formulário")
        ui.checkbox(key=f"sale_cancel_consent_{quote['id']}").check().run()
        ui.button(key=f"sale_cancel_submit_{quote['id']}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.position()["quantity"],5)
        self.assertIn("CANCELADA",ui.code[0].value)

    def test_ui_sales_submenus_isolate_creation_and_preserve_draft(self):
        quote = self.quote()
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.button_group(key="sale_view").value,"Consultar")
        self.assertIsNone(ui.selectbox(key="sale_selected").value)
        self.assertFalse(any(widget.key == "sale_customer" for widget in ui.selectbox))
        self.assertFalse(any(widget.key.startswith("sale_cancel_submit_") for widget in ui.button if widget.key))
        ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
        self.assertFalse(ui.exception)
        self.assertFalse(any(widget.key == "sale_selected" for widget in ui.selectbox))
        self.assertFalse(any(widget.key == "sale_search" for widget in ui.text_input))
        ui.selectbox(key="sale_customer").set_value(self.customer["id"])
        ui.selectbox(key="sale_line_product").set_value(self.products[0]["id"]).run()
        ui.number_input(key="sale_line_quantity").set_value(3)
        ui.text_input(key=f"sale_line_price_{self.products[0]['id']}").set_value("42,00")
        ui.button(key="sale_add_line").click().run()
        draft = list(ui.session_state["sale_lines"])
        token = ui.session_state["sale_creation_key"]
        ui.button_group(key="sale_view").set_value("Consultar").run()
        ui.selectbox(key="sale_selected").set_value(quote["id"]).run()
        self.assertFalse(ui.exception)
        self.assertTrue(any(widget.key == "sale_back" for widget in ui.button))
        self.assertFalse(any(widget.key == "sale_search" for widget in ui.text_input))
        ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.selectbox(key="sale_customer").value,self.customer["id"])
        self.assertEqual(ui.number_input(key="sale_line_quantity").value,3)
        self.assertEqual(ui.text_input(key=f"sale_line_price_{self.products[0]['id']}").value,"42,00")
        self.assertEqual(ui.session_state["sale_lines"],draft)
        self.assertEqual(ui.session_state["sale_creation_key"],token)
        ui.button(key="sale_save_quote").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.button_group(key="sale_view").value,"Consultar")
        self.assertEqual(self.sales.detail(self.identity,ui.session_state["sale_selected"])["sale"]["total"],Decimal("126.00"))
        self.assertEqual(ui.session_state["sale_lines"],[])
        self.assertTrue(any(widget.key == "sale_back" for widget in ui.button))

    def test_ui_sales_search_status_and_return_to_results(self):
        quote = self.quote()
        cancelled = self.quote()
        self.sales.cancel(self.identity,cancelled["id"],"Teste do filtro",uuid4())
        ui = self.app().run()
        ui.button_group(key="module").set_value("Vendas").run()
        ui.text_input(key="sale_search").set_value(self.customer["name"]).run()
        ui.selectbox(key="sale_status_filter").set_value("CANCELLED").run()
        self.assertEqual(ui.selectbox(key="sale_selected").options,[f"Venda #{cancelled['id']} · {self.customer['name']} · Cancelada"])
        ui.selectbox(key="sale_selected").set_value(cancelled["id"]).run()
        self.assertFalse(ui.exception)
        self.assertFalse(any(widget.key == f"sale_cancel_submit_{cancelled['id']}" for widget in ui.button))
        ui.button(key="sale_back").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.text_input(key="sale_search").value,self.customer["name"])
        self.assertEqual(ui.selectbox(key="sale_status_filter").value,"CANCELLED")
        self.assertIsNone(ui.selectbox(key="sale_selected").value)
        ui.selectbox(key="sale_status_filter").set_value("ALL").run()
        ui.text_input(key="sale_search").set_value(str(quote["id"])).run()
        ui.selectbox(key="sale_selected").set_value(quote["id"]).run()
        self.assertFalse(ui.exception)
        ui.button(key="sale_back").click().run()
        ui.text_input(key="sale_search").set_value("sem-resultados-"+uuid4().hex).run()
        self.assertFalse(ui.exception)
        self.assertTrue(ui.info)
        self.assertFalse(any(widget.key == "sale_selected" for widget in ui.selectbox))
        ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
        self.assertFalse(ui.exception)
        self.assertTrue(any(widget.key == "sale_customer" for widget in ui.selectbox))
