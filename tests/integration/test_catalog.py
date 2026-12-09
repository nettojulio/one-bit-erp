"""Integração em banco temporário vazio; nunca escreve fixtures no ERP."""

import time
import unittest
from unittest.mock import patch
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

from erp.core.identity import AccessDenied, GoogleIdentity
from erp.core.database import Database
from erp.core.catalog import CatalogError
from tests.support.database import DatabaseTestCase


class CatalogIntegrationTests(DatabaseTestCase):
    def test_active_catalog_filter_precedes_display_limit(self):
        # O cadastro ativo antigo precisa continuar elegível após 500 inativos recentes.
        prefix = "Volume " + uuid.uuid4().hex
        active = self.service.save(self.identity, "suppliers", {
            "name": prefix + " ativo", "email": "", "phone": "", "active": True,
        })
        with self.admin() as admin:
            with admin.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO erp.suppliers(name,active,created_by) VALUES (%s,false,%s)",
                    [(f"{prefix} inativo {index}", active["created_by"]) for index in range(500)],
                )
        rows = self.service.list(self.identity, "suppliers", prefix, active_only=True)
        self.assertEqual([row["id"] for row in rows], [active["id"]])
        ui = self.app().run()
        # Compras precisa enxergar o fornecedor ativo mesmo sem usar a busca cadastral.
        # As demais referências são cadastros independentes; não exigem movimentos.
        category = self.category()
        self.service.save(self.identity, "products", {
            "name": prefix, "sku": uuid.uuid4().hex, "category_id": category["id"],
            "sale_price": "1.00", "minimum_stock": 0, "active": True,
        })
        self.service.save(self.identity, "stock_locations", {"name": prefix, "active": True})
        ui.button_group(key="module").set_value("Compras").run()
        self.assertFalse(ui.exception)
        ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
        self.assertIn(active["name"], ui.selectbox(key="purchase_supplier").options)

    def test_product_editor_preserves_category_outside_list_limit(self):
        category = self.category()
        product = self.service.save(self.identity, "products", {
            "name": "Produto categoria antiga", "sku": uuid.uuid4().hex,
            "category_id": category["id"], "sale_price": "1.00", "minimum_stock": 0, "active": True,
        })
        self.service.save(self.identity, "categories", {"name": category["name"], "active": False},
                          record_id=category["id"], expected_updated_at=category["updated_at"])
        prefix = uuid.uuid4().hex
        with self.admin() as admin:
            with admin.cursor() as cursor:
                cursor.executemany("INSERT INTO erp.categories(name,active,created_by) VALUES (%s,true,%s)",
                                   [(f"{prefix}-{index}", category["created_by"]) for index in range(501)])
        ui = self.app().run()
        ui.button_group(key="catalog_entity").set_value("Produtos").run()
        ui.selectbox(key="record_products").set_value(product["id"]).run()
        self.assertFalse(ui.exception)
        selected_category = next(item for item in ui.selectbox if item.label == "Categoria")
        self.assertEqual(selected_category.value, category["id"])
        self.assertIn(category["name"] + " (inativa)", selected_category.options)
        next(button for button in ui.button if button.label == "Salvar cadastro").click().run()
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)
        self.assertEqual(self.service.for_entity("products").get(self.identity, product["id"])["category_id"], category["id"])

    def category(self):
        return self.service.save(self.identity, "categories", {"name": "Teste " + uuid.uuid4().hex, "active": True})

    def test_00_products_requires_category(self):
        ui = self.app().run()
        ui.button_group(key="catalog_entity").set_value("Produtos").run()
        self.assertFalse(ui.exception)
        ui.button_group(key="catalog_view_products").set_value("Novo").run()
        self.assertTrue(next(button for button in ui.button if button.label == "Salvar cadastro").disabled)

    def test_app_blocks_unlisted_and_expired_identity(self):
        for changes in ({"email": "outsider@example.invalid"}, {"exp": 0}):
            with self.subTest(changes=changes):
                ui = self.app()
                ui.user.update(changes)
                ui.run()
                self.assertFalse(ui.exception)
                if "exp" in changes:
                    # Logout nativo limpa a identidade; a próxima execução é a entrada.
                    self.assertFalse(ui.user.get("is_logged_in", False))
                    ui.run()
                    self.assertEqual([button.label for button in ui.button],["Entrar com Google"])
                else:
                    self.assertTrue(ui.error)
                    self.assertEqual([button.label for button in ui.button],["Sair"])
                self.assertEqual(len(ui.text_input), 0)

    def test_database_refuses_admin_credential(self):
        admin_url = make_conninfo(**{**self.admin_config, "dbname": self.name})
        with self.assertRaises(PermissionError):
            with Database(admin_url).transaction():
                self.fail("Credencial administrativa aceita")

    def test_crud_all_entities_and_audit(self):
        category = self.category()
        for entity, values in {
            "customers": {"name": "Cliente O'Reilly", "email": "", "phone": "", "active": True},
            "suppliers": {"name": "Fornecedor", "email": "a@example.invalid", "phone": "123", "active": True},
            "stock_locations": {"name": uuid.uuid4().hex, "active": True},
            "products": {"name": "Produto", "sku": uuid.uuid4().hex, "category_id": category["id"],
                         "sale_price": "123,45", "minimum_stock": 1, "active": True},
        }.items():
            with self.subTest(entity=entity):
                row = self.service.save(self.identity, entity, values)
                self.assertIn(row["id"], [item["id"] for item in self.service.list(self.identity, entity)])
                changed = self.service.save(self.identity, entity, {**values, "active": False},
                                            record_id=row["id"], expected_updated_at=row["updated_at"])
                self.assertFalse(changed["active"])
                self.service.delete(self.identity, entity, row["id"], changed["updated_at"])
                with self.database.transaction() as connection:
                    events = connection.execute(
                        "SELECT action FROM erp.catalog_audit WHERE entity=%s AND record_id=%s ORDER BY id", (entity,row["id"]),
                    ).fetchall()
                    self.assertEqual([item["action"] for item in events], ["create","update","delete"])
        self.service.delete(self.identity, "categories", category["id"], category["updated_at"])

    def test_references_duplicates_and_validation(self):
        category = self.category()
        values = {"name": "Peça", "sku": uuid.uuid4().hex, "category_id": category["id"],
                  "sale_price": "10.00", "minimum_stock": 0, "active": True}
        self.service.save(self.identity, "products", values)
        with self.assertRaises(CatalogError):
            self.service.delete(self.identity, "categories", category["id"], category["updated_at"])
        with self.assertRaises(CatalogError):
            self.service.save(self.identity, "products", {**values, "sku": values["sku"].upper()})
        for price in ("-1", "1.999", "NaN", "Infinity"):
            with self.subTest(price=price), self.assertRaises(CatalogError):
                self.service.save(self.identity, "products", {**values, "sale_price": price})

    def test_stale_update_rejected(self):
        row = self.category()
        self.service.save(self.identity, "categories", {"name": row["name"] + " editado", "active": True},
                          record_id=row["id"], expected_updated_at=row["updated_at"])
        with self.assertRaises(CatalogError):
            self.service.save(self.identity, "categories", {"name": "sobrescrever", "active": True},
                              record_id=row["id"], expected_updated_at=row["updated_at"])

    def test_denies_service_calls_and_inactive_user(self):
        with self.assertRaises(AccessDenied):
            self.service.list(None, "customers")
        other = GoogleIdentity("other", "other@example.invalid", "Other", time.time()+600)
        with self.assertRaises(AccessDenied):
            self.service.save(other, "customers", {"name": "Negado", "email": "", "phone": "", "active": True})
        self.service.list(self.identity, "customers")
        with self.admin() as admin:
            admin.execute("UPDATE erp.users SET active=false WHERE google_subject=%s", (self.identity.subject,))
        try:
            with self.assertRaises(AccessDenied):
                self.service.list(self.identity, "customers")
        finally:
            with self.admin() as admin:
                admin.execute("UPDATE erp.users SET active=true WHERE google_subject=%s", (self.identity.subject,))

    def test_restricted_role_and_immutable_audit(self):
        for statement in ("CREATE TABLE erp.forbidden(id int)", "DELETE FROM erp.catalog_audit",
                          "UPDATE erp.users SET active=false", "SELECT * FROM sit_internal.schema_migrations"):
            with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with self.database.transaction() as connection:
                    connection.execute(statement)

    def test_audit_failure_rolls_back_business_write(self):
        name = "Rollback " + uuid.uuid4().hex
        with patch.object(self.service.for_entity("categories"), "_audit", side_effect=CatalogError("falha de auditoria simulada")):
            with self.assertRaises(CatalogError):
                self.service.save(self.identity, "categories", {"name": name, "active": True})
        self.assertEqual(self.service.list(self.identity, "categories", name), [])

    def test_ui_create_edit_delete_and_product_empty_state(self):
        ui = self.app().run()
        self.assertFalse(ui.exception)
        ui.button_group(key="catalog_view_customers").set_value("Novo").run()
        next(item for item in ui.text_input if item.label == "Nome").set_value("Cliente formulário")
        ui.button(key="catalog_save_customers").click().run()
        self.assertFalse(ui.exception)
        rows = self.service.list(self.identity, "customers", "Cliente formulário")
        self.assertEqual(len(rows), 1)
        ui.selectbox[0].select(rows[0]["id"]).run()
        self.assertFalse(ui.exception)
        next(item for item in ui.text_input if item.label == "Nome").set_value("Cliente editado")
        next(button for button in ui.button if button.label == "Salvar cadastro").click().run()
        self.assertFalse(ui.exception)
        ui.checkbox[1].check().run()
        next(button for button in ui.button if button.label == "Excluir cadastro").click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.service.list(self.identity, "customers", "Cliente editado"), [])
        ui.button_group(key="catalog_entity").set_value("Produtos").run()
        self.assertFalse(ui.exception)


if __name__ == "__main__":
    unittest.main()
