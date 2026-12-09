from decimal import Decimal

from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures
from erp.core.validation import today
from erp.modules.finance.service import FinanceService


class IntegratedFlowTests(SalesFixtures,DatabaseTestCase):

    def setUp(self):
        SalesFixtures.setUp(self)
        self.finance = FinanceService(self.database,[self.email])

    def test_purchase_direct_sale_assembly_payments_and_cash_in_one_app_session(self):
        # Cadastros de referência pelos serviços reais; todas as operações abaixo pela UI.
        ui = self.app().run()
        ui.button_group(key='module').set_value('Compras').run()
        ui.button_group(key="purchase_view").set_value("Novo pedido de compra").run()
        ui.selectbox(key='purchase_supplier').set_value(self.supplier['id'])
        ui.selectbox(key='line_product').set_value(self.products[0]['id'])
        ui.selectbox(key='line_location').set_value(self.location['id'])
        ui.number_input(key='line_quantity').set_value(5)
        ui.text_input(key='line_cost').set_value('10.00')
        ui.button(key='purchase_add_line').click().run()
        ui.button(key='purchase_save_draft').click().run()
        purchase_id = ui.session_state['purchase_selected']
        ui.checkbox(key=f'receipt_confirm_{purchase_id}').check()
        ui.button(key=f'receipt_submit_{purchase_id}').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(self.position()['quantity'],5)
        payable = self.purchases.detail(self.identity,purchase_id)['title']
        ui.button_group(key='module').set_value('Contas a pagar').run()
        ui.selectbox(key='finance_title_PAYABLE').set_value(payable['id']).run()
        ui.checkbox(key=f"finance_settle_consent_{payable['id']}_initial").check()
        ui.button(key=f"finance_settle_submit_{payable['id']}_initial").click().run()
        self.assertFalse(ui.exception)
        sales = []
        for kind in ('COMPONENTS','ASSEMBLY'):
            ui.button_group(key='module').set_value('Vendas').run()
            ui.button_group(key="sale_view").set_value("Novo orçamento/pedido").run()
            ui.selectbox(key='sale_kind').set_value(kind).run()
            ui.selectbox(key='sale_customer').set_value(self.customer['id'])
            ui.selectbox(key='sale_line_product').set_value(self.products[0]['id']).run()
            ui.selectbox(key='sale_line_location').set_value(self.location['id'])
            ui.number_input(key='sale_line_quantity').set_value(1)
            ui.text_input(key=f"sale_line_price_{self.products[0]['id']}").set_value('20.50')
            if kind == 'ASSEMBLY':
                ui.text_input(key='sale_service_fee').set_value('50.00')
            ui.button(key='sale_add_line').click().run()
            ui.button(key='sale_save_quote').click().run()
            sale_id = ui.session_state['sale_selected']
            ui.checkbox(key=f'sale_confirm_consent_{sale_id}').check()
            ui.button(key=f'sale_confirm_submit_{sale_id}').click().run()
            self.assertFalse(ui.exception)
            detail = self.sales.detail(self.identity,sale_id)
            if kind == 'ASSEMBLY':
                self.assertEqual((self.position()['quantity'],self.position()['reserved']),(4,1))
                order_id = detail['assembly']['id']
                ui.button_group(key='module').set_value('Montagem').run()
                ui.selectbox(key='assembly_selected').set_value(order_id).run()
                ui.checkbox(key=f'assembly_start_consent_{order_id}').check()
                ui.button(key=f'assembly_start_submit_{order_id}').click().run()
                ui.text_area(key=f'assembly_notes_{order_id}').set_value('Conferidos compatibilidade, boot e funcionamento')
                ui.checkbox(key=f'assembly_complete_consent_{order_id}').check()
                ui.button(key=f'assembly_complete_submit_{order_id}').click().run()
                self.assertFalse(ui.exception)
                ui.button_group(key='module').set_value('Vendas').run()
                ui.selectbox(key='sale_selected').set_value(sale_id).run()
            ui.checkbox(key=f'sale_delivery_consent_{sale_id}').check()
            ui.button(key=f'sale_delivery_submit_{sale_id}').click().run()
            self.assertFalse(ui.exception)
            title = detail['title']
            ui.button_group(key='module').set_value('Contas a receber').run()
            ui.selectbox(key='finance_title_RECEIVABLE').set_value(title['id']).run()
            ui.checkbox(key=f"finance_settle_consent_{title['id']}_initial").check()
            ui.button(key=f"finance_settle_submit_{title['id']}_initial").click().run()
            self.assertFalse(ui.exception)
            sales.append(sale_id)
        self.assertEqual((self.position()['quantity'],self.position()['reserved']),(3,0))
        # Nova instância representa reabertura da aplicação; dados devem vir do banco.
        reopened = self.app().run()
        reopened.button_group(key='module').set_value('Fluxo de caixa').run()
        self.assertFalse(reopened.exception)
        self.assertFalse(reopened.error)
        report = self.finance.cashflow(self.identity,today(),today())
        self.assertEqual((report['inflows'],report['outflows'],report['closing']),(Decimal('91.00'),Decimal('50.00'),Decimal('41.00')))
        self.assertEqual(report['movement_count'],3)
        self.assertEqual(self.finance.reconcile(self.identity),dict(checked=3,inconsistent=0))
        self.assertTrue(all(self.sales.detail(self.identity,sale_id)['sale']['status'] == 'DELIVERED' for sale_id in sales))
