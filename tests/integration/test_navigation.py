"""Submenus: isolamento de tarefas, rascunhos e retorno sem efeitos comerciais."""
from decimal import Decimal
from uuid import uuid4

from erp.core.validation import today
from erp.modules.finance.service import FinanceService
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


def widget(items,label):
    return next(item for item in items if item.label == label)


class NavigationIntegrationTests(SalesFixtures,DatabaseTestCase):
    def healthy(self,ui):
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)

    def test_all_catalogs_separate_creation_and_keep_drafts(self):
        ui = self.app().run()
        for label,entity in (("Clientes","customers"),("Fornecedores","suppliers"),("Categorias","categories"),("Locais de estoque","stock_locations"),("Produtos","products")):
            ui.button_group(key="catalog_entity").set_value(label).run()
            self.healthy(ui)
            self.assertFalse(any(w.label == "Nome" for w in ui.text_input))
            self.assertIsNone(ui.selectbox(key=f"record_{entity}").value)
            ui.button_group(key=f"catalog_view_{entity}").set_value("Novo").run()
            widget(ui.text_input,"Nome").set_value("Rascunho "+label).run()
            ui.button_group(key=f"catalog_view_{entity}").set_value("Consultar").run()
            self.assertFalse(any(w.label == "Nome" for w in ui.text_input))
            ui.button_group(key=f"catalog_view_{entity}").set_value("Novo").run()
            self.healthy(ui)
            self.assertEqual(widget(ui.text_input,"Nome").value,"Rascunho "+label)
            self.assertFalse(any(w.key == f"record_{entity}" for w in ui.selectbox))

    def test_purchase_draft_filters_and_focused_details(self):
        purchase = self.seed_stock()
        ui = self.app().run()
        ui.button_group(key="module").set_value("Compras").run()
        self.assertIsNone(ui.selectbox(key="purchase_selected").value)
        ui.text_input(key="purchase_search").set_value(self.supplier["name"]).run()
        ui.selectbox(key="purchase_selected").set_value(purchase["id"]).run()
        self.healthy(ui)
        self.assertFalse(any(w.key == "purchase_search" for w in ui.text_input))
        ui.button(key="purchase_selected_back").click().run()
        self.assertEqual(ui.text_input(key="purchase_search").value,self.supplier["name"])
        ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
        ui.selectbox(key="purchase_supplier").set_value(self.supplier["id"])
        ui.selectbox(key="line_product").set_value(self.products[0]["id"])
        ui.selectbox(key="line_location").set_value(self.location["id"])
        ui.number_input(key="line_quantity").set_value(4)
        ui.text_input(key="line_cost").set_value("8,50")
        ui.button(key="purchase_add_line").click().run()
        lines = list(ui.session_state["purchase_lines"])
        token = ui.session_state["purchase_creation_key"]
        ui.button_group(key="purchase_view").set_value("Consultar").run()
        self.assertFalse(any(w.key == "purchase_supplier" for w in ui.selectbox))
        ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
        self.healthy(ui)
        self.assertEqual(ui.number_input(key="line_quantity").value,4)
        self.assertEqual(ui.text_input(key="line_cost").value,"8,50")
        self.assertEqual(ui.session_state["purchase_lines"],lines)
        self.assertEqual(ui.session_state["purchase_creation_key"],token)
        ui.button(key="purchase_save_draft").click().run()
        self.healthy(ui)
        self.assertEqual(ui.button_group(key="purchase_view").value,"Consultar")
        saved = self.purchases.detail(self.identity,ui.session_state["purchase_selected"])
        self.assertEqual(saved["purchase"]["total"],Decimal("34.00"))

    def test_assembly_history_does_not_show_execution_controls(self):
        self.seed_stock()
        sale = self.sales.create(self.identity,self.customer["id"],today(),today(),self.lines(),uuid4(),kind="ASSEMBLY",service_fee="50.00")
        self.confirm(sale)
        order = self.sales.detail(self.identity,sale["id"])["assembly"]
        ui = self.app().run()
        ui.button_group(key="module").set_value("Montagem").run()
        self.assertIsNone(ui.selectbox(key="assembly_selected").value)
        ui.text_input(key="assembly_search").set_value(str(order["id"])).run()
        ui.selectbox(key="assembly_selected").set_value(order["id"]).run()
        self.healthy(ui)
        self.assertTrue(any(w.label == "Iniciar montagem" for w in ui.button))
        ui.button(key="assembly_open_history").click().run()
        self.healthy(ui)
        self.assertEqual(ui.button_group(key="assembly_view").value,"Histórico da ordem")
        self.assertFalse(any(w.label == "Iniciar montagem" for w in ui.button))
        self.assertTrue(ui.dataframe)
        ui.button(key="assembly_selected_back").click().run()
        self.assertEqual(ui.text_input(key="assembly_search").value,str(order["id"]))

    def test_finance_history_separates_actions_and_keeps_filters(self):
        purchase = self.seed_stock()
        finance = FinanceService(self.database,[self.email])
        title = self.purchases.detail(self.identity,purchase["id"])["title"]
        finance.settle(self.identity,title["id"],today(),"PIX",uuid4())
        ui = self.app().run()
        ui.button_group(key="module").set_value("Contas a pagar").run()
        self.assertIsNone(ui.selectbox(key="finance_title_PAYABLE").value)
        ui.selectbox(key="finance_status_PAYABLE").set_value("SETTLED").run()
        ui.selectbox(key="finance_title_PAYABLE").set_value(title["id"]).run()
        self.healthy(ui)
        self.assertTrue(any(w.label == "Estornar liquidação" for w in ui.button))
        ui.button(key="finance_history_PAYABLE").click().run()
        self.healthy(ui)
        self.assertEqual(ui.button_group(key="finance_view_PAYABLE").value,"Histórico de liquidações")
        self.assertFalse(any(w.label == "Estornar liquidação" for w in ui.button))
        self.assertEqual(len(ui.dataframe),2)
        ui.button(key="finance_title_PAYABLE_back").click().run()
        self.assertEqual(ui.selectbox(key="finance_status_PAYABLE").value,"SETTLED")
        ui.button_group(key="module").set_value("Contas a receber").run()
        self.healthy(ui)
        self.assertEqual(ui.button_group(key="finance_view_RECEIVABLE").value,"Consultar títulos")

    def test_cashflow_separates_summary_movements_and_reconciliation(self):
        finance = FinanceService(self.database,[self.email])
        title = self.purchases.detail(self.identity,self.seed_stock()["id"])["title"]
        finance.settle(self.identity,title["id"],today(),"PIX",uuid4())
        ui = self.app().run()
        ui.button_group(key="module").set_value("Fluxo de caixa").run()
        self.healthy(ui)
        self.assertFalse(ui.dataframe)
        ui.date_input(key="finance_cash_start").set_value(today()).run()
        ui.button_group(key="finance_cash_view").set_value("Movimentações").run()
        self.healthy(ui)
        self.assertEqual(len(ui.dataframe),1)
        ui.button_group(key="finance_cash_view").set_value("Conciliação").run()
        self.healthy(ui)
        self.assertFalse(ui.date_input)
        self.assertTrue(ui.success)
        ui.button_group(key="finance_cash_view").set_value("Resumo").run()
        self.assertEqual(ui.date_input(key="finance_cash_start").value,today())

    def test_inventory_count_submenu_preserves_inputs_without_consent(self):
        ui = self.app().run()
        ui.button_group(key="module").set_value("Estoque").run()
        ui.button_group(key="inventory_view").set_value("Nova contagem").run()
        self.healthy(ui)
        token = ui.session_state["inventory_count_request"]
        ui.text_input(key=f"inventory_quantity_{token}").set_value("17")
        ui.text_area(key=f"inventory_reason_{token}").set_value("Rascunho de contagem").run()
        widget(ui.checkbox,"Confirmo a quantidade, a justificativa e o ajuste apresentado").check().run()
        self.assertFalse(ui.button(key="inventory_submit").disabled)
        ui.button_group(key="inventory_view").set_value("Histórico de contagens").run()
        self.assertFalse(any(w.key == "inventory_submit" for w in ui.button))
        ui.button_group(key="inventory_view").set_value("Nova contagem").run()
        self.healthy(ui)
        self.assertEqual(ui.session_state["inventory_count_request"],token)
        self.assertEqual(ui.text_input(key=f"inventory_quantity_{token}").value,"17")
        self.assertEqual(ui.text_area(key=f"inventory_reason_{token}").value,"Rascunho de contagem")
        self.assertTrue(ui.button(key="inventory_submit").disabled)
