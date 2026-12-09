from uuid import uuid4
from unittest.mock import patch

from erp.core.validation import today
from erp.ui.tables import open_table_record
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class ContextualDetailsTests(SalesFixtures,DatabaseTestCase):
    def test_row_callback_opens_sale_and_related_title_without_effects(self):
        self.seed_stock(10)
        sale = self.quote()
        self.confirm(sale)
        before = self.position()['quantity']
        ui = self.app().run()
        ui.button_group(key='module').set_value('Vendas').run()
        # Callback nativo testado com o mesmo payload de seleção do Streamlit.
        state = {'grid':{'selection':{'rows':[0]}}}
        with patch('erp.ui.tables.st.session_state',state):
            open_table_record('grid',(sale['id'],),'sale_selected','_sale_detail_id')
        ui.session_state['_sale_detail_id'] = state['_sale_detail_id']
        ui.session_state['sale_selected'] = state['sale_selected']
        ui.run()
        self.assertFalse(ui.exception)
        self.assertFalse(ui.error)
        self.assertTrue(any('registre a entrega' in x.value for x in ui.info))
        ui.button(key='sales_open_title').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.button_group(key='module').value,'Contas a receber')
        self.assertTrue(any('confira o valor' in x.value for x in ui.info))
        ui.button(key='title_open_sale').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.session_state['_sale_detail_id'],sale['id'])
        self.assertEqual(self.position()['quantity'],before)
        self.assertEqual(self.sales.detail(self.identity,sale['id'])['title']['status'],'OPEN')

    def test_purchase_and_assembly_links_keep_explicit_confirmations(self):
        purchase = self.seed_stock(10)
        sale = self.sales.create(self.identity,self.customer['id'],today(),today(),self.lines(),uuid4(),kind='ASSEMBLY',service_fee='50.00')
        self.confirm(sale)
        ui = self.app().run()
        ui.button_group(key='module').set_value('Compras').run()
        ui.selectbox(key='purchase_selected').set_value(purchase['id']).run()
        ui.button(key='purchases_open_title').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.button_group(key='module').value,'Contas a pagar')
        self.assertTrue(ui.checkbox(key=f"finance_settle_consent_{self.purchases.detail(self.identity,purchase['id'])['title']['id']}_initial"))
        ui.button_group(key='module').set_value('Vendas').run()
        ui.selectbox(key='sale_selected').set_value(sale['id']).run()
        ui.button(key='sale_open_assembly').click().run()
        self.assertFalse(ui.exception)
        self.assertTrue(any('separe e confira' in x.value for x in ui.info))
        order = self.sales.detail(self.identity,sale['id'])['assembly']
        self.assertFalse(ui.checkbox(key=f"assembly_start_consent_{order['id']}").value)
        ui.button(key='assembly_open_sale').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.session_state['_sale_detail_id'],sale['id'])
        self.assertEqual(self.sales.detail(self.identity,sale['id'])['assembly']['status'],'OPEN')
