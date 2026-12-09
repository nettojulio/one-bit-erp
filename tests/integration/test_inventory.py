from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import psycopg

from erp.core.errors import ServiceError
from erp.core.identity import AccessDenied
from erp.core.validation import today
from erp.modules.assembly.service import AssemblyService
from erp.modules.finance.service import FinanceService
from erp.modules.inventory.service import InventoryService
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class InventorySearchIntegrationTests(DatabaseTestCase):
    def test_empty_catalogs_and_search_without_matches_explain_next_step(self):
        ui = self.app().run()
        ui.button_group(key="module").set_value("Estoque").run()
        self.assertTrue(ui.info)
        self.assertFalse(ui.button(key="inventory_new").disabled)
        ui.button(key="inventory_new").click().run()
        ui.text_input(key="inventory_product_search").set_value("a").run()
        self.assertFalse(ui.exception)
        self.assertTrue(any("Nenhum produto ativo cadastrado" in item.value for item in ui.info))
        self.assertTrue(any("Nenhum local de estoque ativo cadastrado" in item.value for item in ui.info))
        category = self.service.save(self.identity,"categories",dict(name="Componentes",active=True))
        self.service.save(self.identity,"products",dict(name="Placa de vídeo",sku="GPU-001",
            category_id=category["id"],sale_price="20.50",minimum_stock=0,active=True))
        self.service.save(self.identity,"stock_locations",dict(name="Prateleira A",active=True))
        ui.run()
        self.assertFalse(ui.exception)
        self.assertEqual(len(ui.selectbox(key="inventory_product").options),1)
        ui.text_input(key="inventory_product_search").set_value("inexistente").run()
        self.assertTrue(any("Nenhum produto encontrado para a busca" in item.value for item in ui.info))
        self.assertFalse(any("ativo cadastrado" in item.value for item in ui.info))
        ui.text_input(key="inventory_product_search").set_value("").run()
        ui.text_input(key="inventory_location_search").set_value("inexistente").run()
        self.assertTrue(any("Nenhum local de estoque encontrado para a busca" in item.value for item in ui.info))
        ui.text_input(key="inventory_location_search").set_value("").run()
        self.assertFalse(ui.exception)
        self.assertFalse(any("Nenhum produto" in item.value or "Nenhum local" in item.value for item in ui.info))
        self.assertTrue(ui.button(key="inventory_submit").disabled)


class InventoryIntegrationTests(SalesFixtures, DatabaseTestCase):
    def read(self, product=None):
        return self.inventory.position(self.identity, (product or self.products[0])["id"], self.location["id"])

    def count(self, quantity, *, snapshot=None, key=None, reason="Conferência física", corrects_id=None):
        snapshot = snapshot or self.read()
        return self.inventory.count(self.identity, snapshot["product_id"], snapshot["location_id"],
                                    quantity, reason, snapshot["revision"], key or uuid4(), corrects_id=corrects_id)

    def history(self):
        return self.inventory.history(self.identity, self.products[0]["id"], self.location["id"])

    def test_counts_increase_decrease_unchanged_and_correction_preserve_cash(self):
        finance = FinanceService(self.database, [self.email])
        before = finance.cashflow(self.identity, today(), today())
        empty = self.read()
        self.assertIsNone(self.position())  # Ler uma posição ausente não a cria.
        first = self.count(10, snapshot=empty)
        second = self.count(8, corrects_id=first["id"], reason="Correção após nova conferência")
        third = self.count(8)
        self.assertEqual([row["delta"] for row in (first, second, third)], [10, -2, 0])
        self.assertEqual(second["corrects_id"], first["id"])
        self.assertEqual(len(self.history()), 3)
        self.assertEqual(self.read()["revision"], 3)
        with self.database.transaction() as conn:
            movements = conn.execute("SELECT quantity FROM erp.stock_movements WHERE product_id=%s AND location_id=%s ORDER BY id",
                                     (empty["product_id"], empty["location_id"])).fetchall()
        self.assertEqual([row["quantity"] for row in movements], [10, -2])
        after = finance.cashflow(self.identity, today(), today())
        for key in ("opening", "inflows", "outflows", "closing", "movement_count"):
            self.assertEqual(after[key], before[key])

    def test_retries_changed_payload_and_actor(self):
        snapshot, key = self.read(), uuid4()
        row = self.count(5, snapshot=snapshot, key=key)
        self.count(3)
        self.assertEqual(self.count(5, snapshot=snapshot, key=key)["id"], row["id"])
        self.assertEqual(self.read()["quantity"], 3)
        with self.assertRaises(ServiceError):
            self.count(6, snapshot=snapshot, key=key)
        other, _ = self.other_actor()
        service = InventoryService(self.database, [self.email, other.email])
        with self.assertRaises(ServiceError):
            service.count(other, snapshot["product_id"], snapshot["location_id"], 5,
                          "Conferência física", snapshot["revision"], key)

    def test_reservations_and_stale_read_after_purchase_sale_and_assembly(self):
        empty = self.read()
        purchase = self.seed_stock()
        with self.assertRaises(ServiceError):
            self.count(4, snapshot=empty)
        before_reservation = self.read()
        sale = self.sales.create(self.identity, self.customer["id"], today(), today(), self.lines(), uuid4(),
                                 kind="ASSEMBLY", service_fee="50.00")
        self.confirm(sale)
        with self.assertRaises(ServiceError):
            self.count(4, snapshot=before_reservation)
        with self.assertRaises(ServiceError):
            self.count(1)
        self.count(2)
        self.assertEqual((self.position()["quantity"], self.position()["reserved"]), (2, 2))
        before_start = self.read()
        order = self.sales.detail(self.identity, sale["id"])["assembly"]
        AssemblyService(self.database, [self.email]).start(self.identity, order["id"], today(), uuid4())
        with self.assertRaises(ServiceError):
            self.count(2, snapshot=before_start)
        self.assertEqual((self.position()["quantity"], self.position()["reserved"]), (0, 0))
        self.sales.cancel(self.identity, sale["id"], "Montagem desfeita", uuid4(), components_returned=True)
        before_sale = self.read()
        direct = self.quote()
        self.confirm(direct)
        with self.assertRaises(ServiceError):
            self.count(2, snapshot=before_sale)
        self.sales.cancel(self.identity, direct["id"], "Venda desfeita", uuid4())
        self.count(5)
        self.purchases.cancel(self.identity, purchase["id"], "Compra desfeita", uuid4())
        self.assertEqual(self.position()["quantity"], 0)

    def test_same_balance_after_changes_still_invalidates_snapshot(self):
        self.count(5)
        before = self.read()
        sale = self.quote()
        self.confirm(sale)
        self.sales.cancel(self.identity, sale["id"], "Venda cancelada", uuid4())
        self.assertEqual(self.read()["quantity"], before["quantity"])
        with self.assertRaises(ServiceError):
            self.count(5, snapshot=before)

    def test_failed_movement_rolls_back_count_balance_and_revision(self):
        before = self.read()
        with patch.object(self.inventory, "_movement", side_effect=ServiceError("Falha simulada")):
            with self.assertRaises(ServiceError):
                self.count(10)
        self.assertEqual(self.read(), before)
        self.assertFalse(self.history())
        self.assertIsNone(self.position())

    def test_two_actors_count_same_snapshot_once(self):
        self.seed_stock()
        snapshot = self.read()
        other, _ = self.other_actor()
        service = InventoryService(self.database, [self.email, other.email])
        barrier = Barrier(2)

        def count(actor):
            barrier.wait(timeout=5)
            try:
                return service.count(actor, snapshot["product_id"], snapshot["location_id"], 4,
                                     "Conferência concorrente", snapshot["revision"], uuid4())
            except ServiceError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(count, actor) for actor in (self.identity, other)]
            self.assertEqual(sum(result.result(timeout=15) is not None for result in results), 1)
        self.assertEqual(len(self.history()), 1)
        self.assertEqual(self.read()["quantity"], 4)

    def test_count_competes_with_sale_without_overselling(self):
        self.seed_stock()
        sale = self.quote(self.lines(5))
        snapshot = self.read()
        other, sales = self.other_actor()
        barrier = Barrier(2)

        def run(operation):
            barrier.wait(timeout=5)
            try:
                return operation()
            except ServiceError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run, operation) for operation in (
                lambda: self.count(2, snapshot=snapshot),
                lambda: sales.confirm(other, sale["id"], today(), uuid4()),
            )]
            self.assertEqual(sum(f.result(timeout=15) is not None for f in futures), 1)
        self.assertGreaterEqual(self.position()["quantity"], 0)

    def test_access_inactive_resources_and_correction_position(self):
        for operation in (
            lambda: self.inventory.position(None, self.products[0]["id"], self.location["id"]),
            lambda: self.inventory.history(None, self.products[0]["id"], self.location["id"]),
            lambda: self.inventory.count(None, self.products[0]["id"], self.location["id"], 0, "Contagem", 0, uuid4()),
        ):
            with self.assertRaises(AccessDenied):
                operation()
        second = self.count(1, snapshot=self.read(self.products[1]))
        with self.assertRaises(ServiceError):
            self.count(1, corrects_id=second["id"])
        with self.admin() as admin:
            admin.execute("UPDATE erp.products SET active=false WHERE id=%s", (self.products[0]["id"],))
        with self.assertRaises(ServiceError):
            self.count(1, snapshot=dict(product_id=self.products[0]["id"], location_id=self.location["id"], revision=0))

    def test_immutable_history_and_movement_origin_constraints(self):
        row = self.count(0)
        for statement in ("DELETE FROM erp.inventory_counts", "UPDATE erp.inventory_counts SET reason='alterado'",
                          "UPDATE erp.stock_positions SET revision=0"):
            with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with self.database.transaction() as conn:
                    conn.execute(statement)
        with self.admin() as admin:
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                admin.execute("INSERT INTO erp.stock_movements(product_id,location_id,inventory_count_id,kind,quantity,business_on,created_by) "
                              "VALUES (%s,%s,%s,'INVENTORY_ADJUSTMENT',4,%s,%s)",
                              (row["product_id"], row["location_id"], row["id"], today(), row["created_by"]))

    def test_large_count_uses_bigint_movement_without_truncation(self):
        quantity = 9223372036854775807
        first = self.count(quantity)
        second = self.count(0)
        self.assertEqual((first["delta"], second["delta"]), (quantity, -quantity))
        self.assertEqual(self.position()["quantity"], 0)

    def inventory_app(self):
        ui = self.app().run()
        ui.button_group(key="module").set_value("Estoque").run()
        ui.button(key="inventory_new").click().run()
        ui.selectbox(key="inventory_product").set_value(self.products[0]["id"]).run()
        ui.selectbox(key="inventory_location").set_value(self.location["id"]).run()
        return ui

    @staticmethod
    def enter_count(ui, quantity, reason):
        next(item for item in ui.text_input if item.label == "Quantidade física contada").set_value(str(quantity))
        next(item for item in ui.text_area if item.label == "Justificativa da contagem").set_value(reason)
        ui.run()

    @staticmethod
    def consent(ui):
        return next(item for item in ui.checkbox if item.label == "Confirmo a quantidade, a justificativa e o ajuste apresentado")

    def test_ui_preview_consent_reset_and_history(self):
        ui = self.inventory_app()
        self.assertFalse(ui.exception)
        self.assertTrue(any(item.value == "Registrar contagem física" for item in ui.subheader))
        self.assertTrue(ui.button(key="inventory_submit").disabled)
        self.enter_count(ui, 7, "Conferência pela interface")
        self.assertTrue(any("Ajuste proposto: +7" in item.value for item in ui.markdown))
        self.consent(ui).check().run()
        self.enter_count(ui, 8, "Conferência pela interface")
        self.assertFalse(self.consent(ui).value)
        self.assertTrue(ui.button(key="inventory_submit").disabled)
        self.consent(ui).check().run()
        ui.button(key="inventory_submit").click().run()
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)
        self.assertTrue(ui.success)
        self.assertEqual(self.read()["quantity"], 8)
        self.assertEqual(len(self.history()), 1)
        self.assertTrue(any(item.value == "Histórico de contagens" for item in ui.subheader))
        ui.button(key="inventory_new").click().run()
        self.assertTrue(ui.button(key="inventory_submit").disabled)

    def test_ui_search_details_location_and_count_navigation(self):
        self.seed_stock(5,second_quantity=3)
        ui = self.app().run()
        ui.button_group(key="module").set_value("Estoque").run()
        ui.text_input(key="stock_search").set_value("produto inexistente").run()
        self.assertFalse(ui.exception)
        self.assertTrue(any("Nenhuma posição corresponde aos filtros" in item.value for item in ui.info))
        self.assertFalse(ui.button(key="inventory_new").disabled)
        ui.text_input(key="stock_search").set_value(self.products[0]["sku"]).run()
        ui.selectbox(key="stock_location").set_value(self.location["name"]).run()
        self.assertFalse(ui.exception)
        self.assertEqual(list(ui.dataframe[0].value["SKU"]),[self.products[0]["sku"]])
        self.assertEqual(ui.selectbox(key="inventory_position").value,(self.products[0]["id"],self.location["id"]))
        ui.button(key="inventory_check_position").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.selectbox(key="inventory_product").value,self.products[0]["id"])
        self.assertEqual(ui.selectbox(key="inventory_location").value,self.location["id"])
        self.assertEqual(next(item.value for item in ui.text_input if item.label == "Quantidade física contada"),"5")
        ui.button(key="inventory_back").click().run()
        self.assertFalse(ui.exception)
        self.assertTrue(ui.dataframe)
        ui.button_group(key="inventory_view").set_value("Histórico de contagens").run()
        self.assertFalse(ui.exception)
        self.assertTrue(any(item.value == "Histórico de contagens" for item in ui.subheader))

    def test_ui_stale_count_requires_refresh(self):
        ui = self.inventory_app()
        self.count(6)
        self.enter_count(ui, 5, "Leitura antiga na interface")
        self.consent(ui).check().run()
        ui.button(key="inventory_submit").click().run()
        self.assertFalse(ui.exception)
        self.assertTrue(any("mudaram desde a leitura" in item.value for item in ui.error))
        self.assertEqual(self.read()["quantity"], 6)
        ui.button(key="inventory_refresh").click().run()
        self.enter_count(ui, 5, "Nova conferência na interface")
        self.consent(ui).check().run()
        ui.button(key="inventory_submit").click().run()
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)
        self.assertEqual(self.read()["quantity"], 5)
        self.assertEqual(len(self.history()), 2)
