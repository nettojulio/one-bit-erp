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
from erp.core.authorization import ServiceError
from erp.modules.finance.service import FinanceService


class FinanceIntegrationTests(SalesFixtures,DatabaseTestCase):

    def setUp(self):
        SalesFixtures.setUp(self)
        self.finance = FinanceService(self.database,[self.email])

    def payable(self,quantity=5):
        purchase = self.seed_stock(quantity)
        return self.purchases.detail(self.identity,purchase["id"])["title"]

    def receivable(self,assembly=False):
        if assembly:
            sale = self.sales.create(self.identity,self.customer["id"],today(),today(),self.lines(),uuid4(),kind="ASSEMBLY",service_fee="50.00")
        else:
            sale = self.quote()
        self.confirm(sale)
        return self.sales.detail(self.identity,sale["id"])["title"]

    def settle(self,title,key=None):
        return self.finance.settle(self.identity,title["id"],today(),"PIX",key or uuid4())

    def reverse(self,settlement,key=None):
        return self.finance.reverse(self.identity,settlement["id"],today(),"Correção da liquidação",key or uuid4())

    def cash(self):
        return self.finance.cashflow(self.identity,today(),today())

    def test_00_empty_pages(self):
        ui = self.app().run()
        for area in ("Contas a pagar","Contas a receber","Fluxo de caixa"):
            ui.button_group(key="module").set_value(area).run()
            self.assertFalse(ui.exception)
            self.assertTrue(ui.info)

    def test_payment_receipt_reversals_and_new_settlement(self):
        before = self.cash()
        payable = self.payable()
        receivable = self.receivable()
        self.assertEqual(self.cash()["closing"],before["closing"])
        original_stock = self.position()["quantity"]
        payment,receipt = self.settle(payable),self.settle(receivable)
        self.assertEqual(self.cash()["closing"]-before["closing"],Decimal("-9.00"))
        self.assertEqual(self.cash()["outflows"]-before["outflows"],Decimal("50.00"))
        self.assertEqual(self.cash()["inflows"]-before["inflows"],Decimal("41.00"))
        self.assertEqual(self.finance.detail(self.identity,payable["id"])["title"]["status"],"SETTLED")
        self.reverse(payment)
        self.assertEqual(self.cash()["closing"]-before["closing"],Decimal("41.00"))
        self.reverse(receipt)
        self.assertEqual(self.cash()["closing"],before["closing"])
        self.assertEqual(self.position()["quantity"],original_stock)
        renewed = self.settle(receivable)
        self.assertNotEqual(renewed["id"],receipt["id"])
        # Retry antigo do estorno não reabre a nova liquidação.
        self.reverse(receipt)
        self.assertEqual(self.finance.detail(self.identity,receivable["id"])["title"]["status"],"SETTLED")
        self.assertEqual(self.cash()["closing"]-before["closing"],Decimal("41.00"))
        self.assertEqual(self.finance.reconcile(self.identity)["inconsistent"],0)

    def test_idempotency_keys_changed_payload_and_stale_retry(self):
        payable = self.payable()
        key = uuid4()
        row = self.settle(payable,key)
        self.assertEqual(self.settle(payable,key)["id"],row["id"])
        with self.assertRaises(ServiceError):
            self.settle(payable)
        with self.assertRaises(ServiceError):
            self.finance.settle(self.identity,payable["id"],today(),"CASH",key)
        second = self.receivable()
        with self.assertRaises(ServiceError):
            self.settle(second,key)
        reverse_key = uuid4()
        self.reverse(row,reverse_key)
        for _ in range(2):
            self.assertEqual(self.reverse(row,reverse_key)["status"],"REVERSED")
        self.assertEqual(self.settle(payable,key)["status"],"REVERSED")
        self.assertEqual(self.finance.detail(self.identity,payable["id"])["title"]["status"],"OPEN")
        with self.assertRaises(ServiceError):
            self.finance.reverse(self.identity,row["id"],today(),"Outra justificativa",uuid4())
        self.settle(payable)
        self.assertEqual(len(self.finance.detail(self.identity,payable["id"])["settlements"]),2)

    def test_settled_origin_cancellation_requires_reversal(self):
        payable = self.payable()
        receivable = self.receivable()
        payment,receipt = self.settle(payable),self.settle(receivable)
        with self.assertRaises(ServiceError):
            self.purchases.cancel(self.identity,payable["purchase_id"],"Compra paga",uuid4())
        with self.assertRaises(ServiceError):
            self.sales.cancel(self.identity,receivable["sale_id"],"Venda recebida",uuid4())
        self.reverse(receipt)
        self.sales.cancel(self.identity,receivable["sale_id"],"Venda desfeita",uuid4())
        self.reverse(payment)
        self.purchases.cancel(self.identity,payable["purchase_id"],"Compra desfeita",uuid4())
        self.reverse(payment)  # Retry de estorno após cancelamento preserva título cancelado.
        self.assertEqual(self.finance.detail(self.identity,payable["id"])["title"]["status"],"CANCELLED")
        for title in (payable,receivable):
            with self.assertRaises(ServiceError):
                self.settle(title)
        self.assertEqual(self.position()["quantity"],0)
        self.assertEqual(self.finance.reconcile(self.identity)["inconsistent"],0)

    def test_assembly_service_in_single_receipt_and_reservation_unchanged(self):
        self.seed_stock()
        title = self.receivable(assembly=True)
        row = self.settle(title)
        self.assertEqual(row["amount"],Decimal("91.00"))
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,2))
        with self.assertRaises(ServiceError):
            self.sales.cancel(self.identity,title["sale_id"],"PC recebido",uuid4())
        self.reverse(row)
        self.sales.cancel(self.identity,title["sale_id"],"PC cancelado",uuid4())
        self.assertEqual((self.position()["quantity"],self.position()["reserved"]),(5,0))
        self.assertEqual(self.finance.reconcile(self.identity)["inconsistent"],0)

    def test_failure_rolls_back_settlement_and_reversal(self):
        title = self.payable()
        before = self.cash()
        with patch.object(self.finance,"_event",side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
            self.settle(title)
        detail = self.finance.detail(self.identity,title["id"])
        self.assertEqual(detail["title"]["status"],"OPEN")
        self.assertFalse(detail["settlements"])
        self.assertEqual(self.cash()["closing"],before["closing"])
        row = self.settle(title)
        with patch.object(self.finance,"_event",side_effect=ServiceError("falha")),self.assertRaises(ServiceError):
            self.reverse(row)
        detail = self.finance.detail(self.identity,title["id"])
        self.assertEqual(detail["title"]["status"],"SETTLED")
        self.assertEqual(detail["settlements"][0]["status"],"ACTIVE")
        self.assertEqual(len(detail["events"]),1)
        self.assertEqual(self.cash()["closing"]-before["closing"],-title["amount"])

    def test_historical_cash_preserves_original_and_reversal_dates(self):
        day = today()-timedelta(days=10)
        purchase = self.purchases.create(self.identity,self.supplier["id"],day,day,
                    [dict(product_id=self.products[0]["id"],location_id=self.location["id"],quantity=5,unit_cost="10.00")],uuid4())
        self.purchases.receive(self.identity,purchase["id"],day,uuid4())
        payable = self.purchases.detail(self.identity,purchase["id"])["title"]
        self.finance.settle(self.identity,payable["id"],day+timedelta(days=1),"TRANSFER",uuid4())
        sale = self.sales.create(self.identity,self.customer["id"],day+timedelta(days=2),day+timedelta(days=3),self.lines(),uuid4())
        self.sales.confirm(self.identity,sale["id"],day+timedelta(days=2),uuid4())
        title = self.sales.detail(self.identity,sale["id"])["title"]
        receipt = self.finance.settle(self.identity,title["id"],day+timedelta(days=3),"CASH",uuid4())
        self.finance.reverse(self.identity,receipt["id"],day+timedelta(days=8),"Recebimento devolvido",uuid4())
        report = self.finance.cashflow(self.identity,day+timedelta(days=4),day+timedelta(days=7))
        self.assertEqual((report["opening"],report["closing"]),(Decimal("-9.00"),Decimal("-9.00")))
        self.assertEqual(report["movement_count"],0)
        report = self.finance.cashflow(self.identity,day+timedelta(days=8),day+timedelta(days=8))
        self.assertEqual((report["opening"],report["outflows"],report["closing"]),(Decimal("-9.00"),Decimal("41.00"),Decimal("-50.00")))
        self.assertEqual(report["movements"][0]["action"],"REVERSED")
        with self.assertRaises(ServiceError):
            self.finance.settle(self.identity,title["id"],day+timedelta(days=7),"CASH",uuid4())

    def test_dates_methods_notes_and_access(self):
        title = self.payable()
        for business_on,method,notes in ((today()+timedelta(days=1),"PIX",""),(today()-timedelta(days=1),"PIX",""),
                                       (today(),"BOLETO",""),(today(),"PIX","x"*501)):
            with self.subTest(method=method,business_on=business_on),self.assertRaises(ServiceError):
                self.finance.settle(self.identity,title["id"],business_on,method,uuid4(),notes=notes)
        for operation in (lambda:self.finance.settle(None,title["id"],today(),"PIX",uuid4()),
                          lambda:self.finance.titles(None),lambda:self.finance.cashflow(None,today(),today()),
                          lambda:self.finance.reconcile(None)):
            with self.assertRaises(AccessDenied):
                operation()
        row = self.settle(title)
        for business_on,reason in ((today()-timedelta(days=1),"Data errada"),(today(),""),(today()+timedelta(days=1),"Futuro")):
            with self.subTest(business_on=business_on),self.assertRaises(ServiceError):
                self.finance.reverse(self.identity,row["id"],business_on,reason,uuid4())
        with self.assertRaises(ServiceError):
            self.finance.cashflow(self.identity,today(),today()-timedelta(days=1))
        with self.admin() as admin:
            admin.execute("UPDATE erp.users SET active=false WHERE google_subject=%s",(self.identity.subject,))
        try:
            with self.assertRaises(AccessDenied):
                self.reverse(row)
        finally:
            with self.admin() as admin:
                admin.execute("UPDATE erp.users SET active=true WHERE google_subject=%s",(self.identity.subject,))

    def test_two_actors_settle_and_reverse_same_title_once(self):
        title = self.payable()
        other,_ = self.other_actor()
        finance = FinanceService(self.database,[self.email,other.email])
        barrier = Barrier(2)
        def settle(actor):
            barrier.wait(timeout=5)
            try:
                return finance.settle(actor,title["id"],today(),"PIX",uuid4())
            except ServiceError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(settle,actor) for actor in (self.identity,other)]
            rows = [f.result(timeout=15) for f in futures]
        self.assertEqual(sum(row is not None for row in rows),1)
        winner = next(row for row in rows if row is not None)
        barrier = Barrier(2)
        def reverse(actor):
            barrier.wait(timeout=5)
            return finance.reverse(actor,winner["id"],today(),"Estorno concorrente",uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(reverse,actor) for actor in (self.identity,other)]
            self.assertTrue(all(f.result(timeout=15)["status"] == "REVERSED" for f in futures))
        detail = self.finance.detail(self.identity,title["id"])
        self.assertEqual(len(detail["settlements"]),1)
        self.assertEqual([e["action"] for e in detail["events"]],["SETTLED","REVERSED"])

    def test_cancellation_competes_with_payment_or_receipt(self):
        for is_sale in (False,True):
            with self.subTest(is_sale=is_sale):
                payable = self.payable()
                title = self.receivable() if is_sale else payable
                other,_ = self.other_actor()
                finance = FinanceService(self.database,[self.email,other.email])
                barrier = Barrier(2)
                def run(operation):
                    barrier.wait(timeout=5)
                    try:
                        return operation()
                    except ServiceError:
                        return None
                cancel = (lambda:self.sales.cancel(self.identity,title["sale_id"],"Cancelamento concorrente",uuid4())) if is_sale else (
                          lambda:self.purchases.cancel(self.identity,title["purchase_id"],"Cancelamento concorrente",uuid4()))
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(run,operation) for operation in (
                        lambda:finance.settle(other,title["id"],today(),"PIX",uuid4()),cancel,
                    )]
                    results = [f.result(timeout=15) for f in futures]
                self.assertEqual(sum(row is not None for row in results),1)
                detail = self.finance.detail(self.identity,title["id"])
                self.assertIn(detail["title"]["status"],("CANCELLED","SETTLED"))
                self.assertEqual(len(detail["settlements"]),1 if detail["title"]["status"] == "SETTLED" else 0)
        self.assertEqual(self.finance.reconcile(self.identity)["inconsistent"],0)

    def test_permissions_unique_active_and_amount_origin_constraints(self):
        title = self.payable()
        row = self.settle(title)
        for statement in ("DELETE FROM erp.settlements","UPDATE erp.settlements SET amount=1", "DELETE FROM erp.financial_events",
                          "UPDATE erp.financial_events SET notes='alterado'","INSERT INTO erp.cash_movements(settlement_id) VALUES (1)"):
            with self.subTest(statement=statement),self.assertRaises(psycopg.Error):
                with self.database.transaction() as connection:
                    connection.execute(statement)
        for amount,kind,error in ((title["amount"],title["kind"],psycopg.errors.UniqueViolation),
                                  (Decimal("1.00"),title["kind"],psycopg.errors.ForeignKeyViolation),
                                  (title["amount"],"RECEIVABLE",psycopg.errors.ForeignKeyViolation)):
            with self.subTest(amount=amount,kind=kind),self.assertRaises(error):
                with self.database.transaction() as connection:
                    connection.execute("INSERT INTO erp.settlements(title_id,kind,amount,request_key,settled_on,method,created_by,status,reversed_on,reversed_by,reversed_at,reversal_key,reversal_reason) "
                                       "VALUES (%s,%s,%s,%s,%s,'PIX',%s,%s,%s,%s,%s,%s,%s)",
                                       (title["id"],kind,amount,uuid4(),today(),row["created_by"],"ACTIVE" if error is psycopg.errors.UniqueViolation else "REVERSED",
                                        None if error is psycopg.errors.UniqueViolation else today(),None if error is psycopg.errors.UniqueViolation else row["created_by"],
                                        None if error is psycopg.errors.UniqueViolation else row["created_at"],None if error is psycopg.errors.UniqueViolation else uuid4(),
                                        None if error is psycopg.errors.UniqueViolation else "Teste constraint"))

    def test_filters_overview_and_reconciliation_detects_corruption(self):
        before = self.finance.overview(self.identity)
        title = self.payable()
        self.assertEqual(self.finance.overview(self.identity)["payable"]-before["payable"],title["amount"])
        ids = lambda rows:{r["id"] for r in rows}
        self.assertIn(title["id"],ids(self.finance.titles(self.identity,"PAYABLE","OPEN","TODAY")))
        self.assertNotIn(title["id"],ids(self.finance.titles(self.identity,"RECEIVABLE")))
        self.settle(title)
        self.assertNotIn(title["id"],ids(self.finance.titles(self.identity,"PAYABLE","OPEN")))
        self.assertEqual(self.finance.overview(self.identity)["payable"],before["payable"])
        with self.admin() as admin:
            admin.execute("UPDATE erp.financial_titles SET status='OPEN' WHERE id=%s",(title["id"],))
        try:
            self.assertEqual(self.finance.reconcile(self.identity)["inconsistent"],1)
        finally:
            with self.admin() as admin:
                admin.execute("UPDATE erp.financial_titles SET status='SETTLED' WHERE id=%s",(title["id"],))

    def test_cash_totals_include_movements_beyond_display_limit(self):
        title = self.payable()
        before = self.cash()
        # Fixture de volume isolada; cada ciclo preserva o efeito original e o estorno.
        with self.admin() as admin:
            with admin.cursor() as cursor:
                cursor.executemany("INSERT INTO erp.settlements(title_id,kind,amount,request_key,settled_on,method,created_by,status,reversed_on,reversed_by,reversed_at,reversal_key,reversal_reason) "
                                   "VALUES (%s,'PAYABLE',%s,%s,%s,'PIX',%s,'REVERSED',%s,%s,now(),%s,'Fixture de volume')",
                                   [(title["id"],title["amount"],uuid4(),today(),title["created_by"],today(),title["created_by"],uuid4()) for _ in range(251)])
        report = self.cash()
        self.assertEqual(len(report["movements"]),500)
        self.assertEqual(report["movement_count"]-before["movement_count"],502)
        self.assertEqual(report["inflows"]-before["inflows"],title["amount"]*251)
        self.assertEqual(report["outflows"]-before["outflows"],title["amount"]*251)
        self.assertEqual(report["closing"],before["closing"])
        page = self.finance.cashflow(self.identity,today(),today(),page=999,page_size=25)
        self.assertEqual(page["page"],page["pages"])
        self.assertGreater(page["page"],20)
        self.assertEqual(page["movement_count"],report["movement_count"])
        self.assertEqual(page["closing"],report["closing"])
        first = self.finance.cashflow(self.identity,today(),today(),page_size=25)
        second = self.finance.cashflow(self.identity,today(),today(),page=2,page_size=25)
        keys = lambda value:{(row["settlement_id"],row["action"]) for row in value["movements"]}
        self.assertFalse(keys(first) & keys(second))

    def test_ui_payment_reversal_new_payment_and_receipt(self):
        payable = self.payable()
        receivable = self.receivable()
        ui = self.app().run()
        ui.button_group(key="module").set_value("Contas a pagar").run()
        ui.selectbox(key="finance_title_PAYABLE").set_value(payable["id"]).run()
        ui.button(key=f"finance_settle_submit_{payable['id']}_initial").click().run()
        self.assertTrue(ui.error)
        self.assertEqual(self.finance.detail(self.identity,payable["id"])["title"]["status"],"OPEN")
        ui.checkbox(key=f"finance_settle_consent_{payable['id']}_initial").check()
        ui.button(key=f"finance_settle_submit_{payable['id']}_initial").click().run()
        self.assertFalse(ui.exception)
        row = self.finance.detail(self.identity,payable["id"])["settlements"][0]
        ui.text_area(key=f"finance_reason_{row['id']}").set_value("Pagamento corrigido na interface")
        ui.checkbox(key=f"finance_reverse_consent_{row['id']}").check()
        ui.button(key=f"finance_reverse_submit_{row['id']}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.finance.detail(self.identity,payable["id"])["title"]["status"],"OPEN")
        ui.checkbox(key=f"finance_settle_consent_{payable['id']}_{row['id']}").check()
        ui.button(key=f"finance_settle_submit_{payable['id']}_{row['id']}").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(len(self.finance.detail(self.identity,payable["id"])["settlements"]),2)
        ui.button_group(key="module").set_value("Contas a receber").run()
        ui.selectbox(key="finance_title_RECEIVABLE").set_value(receivable["id"]).run()
        ui.checkbox(key=f"finance_settle_consent_{receivable['id']}_initial").check()
        ui.button(key=f"finance_settle_submit_{receivable['id']}_initial").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.finance.detail(self.identity,receivable["id"])["title"]["status"],"SETTLED")
        ui.button_group(key="module").set_value("Fluxo de caixa").run()
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)
        ui.button_group(key="finance_cash_view").set_value("Conciliação").run()
        self.assertTrue(any("Conciliação conferida" in item.value for item in ui.success))
