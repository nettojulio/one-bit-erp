from datetime import timedelta
from uuid import uuid4

from erp.core.errors import ServiceError
from erp.core.identity import AccessDenied
from erp.core.validation import today
from erp.modules.assembly.service import AssemblyService
from erp.modules.inventory.movements import KINDS
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class StockMovementsTests(SalesFixtures, DatabaseTestCase):
    def create_movements(self):
        purchase = self.seed_stock(10)
        sale = self.quote()
        self.confirm(sale)
        self.sales.cancel(self.identity,sale['id'],'Conferência de reversão',uuid4())
        assembly_sale = self.sales.create(self.identity,self.customer['id'],today(),today(),self.lines(1),uuid4(),kind='ASSEMBLY',service_fee='50.00')
        self.confirm(assembly_sale)
        order = self.sales.detail(self.identity,assembly_sale['id'])['assembly']
        AssemblyService(self.database,[self.email]).start(self.identity,order['id'],today(),uuid4())
        self.sales.cancel(self.identity,assembly_sale['id'],'Restituição de componentes',uuid4(),components_returned=True)
        extra = self.seed_stock(5)
        self.purchases.cancel(self.identity,extra['id'],'Devolução ao fornecedor',uuid4())
        position = self.position()
        self.inventory.count(self.identity,self.products[0]['id'],self.location['id'],12,'Contagem física de conferência',position['revision'],uuid4())
        return purchase

    def test_all_origins_signs_reversals_snapshots_and_global_totals(self):
        self.create_movements()
        sku = self.products[0]['sku']
        result = self.inventory.movements(self.identity,sku,page_size=2)
        self.assertEqual(result['total'],8)
        self.assertEqual(result['summary']['net'],12)
        self.assertEqual(result['summary']['inflows']-result['summary']['outflows'],12)
        pages = [self.inventory.movements(self.identity,sku,page=n,page_size=2) for n in range(1,5)]
        rows = [row for page in pages for row in page['rows']]
        self.assertEqual(len({row['id'] for row in rows}),8)
        self.assertEqual({row['kind'] for row in rows},set(KINDS))
        self.assertTrue(all(row['author_name'] and row['created_by'] for row in rows))
        for row in rows:
            if row['kind'].endswith('REVERSAL'):
                original = next(x for x in rows if x['id'] == row['reversal_of'])
                self.assertEqual(row['quantity'],-original['quantity'])
        assembly = self.inventory.movements(self.identity,sku,origin='ASSEMBLY')
        self.assertEqual(assembly['total'],2)
        self.assertTrue(all(row['assembly_id'] and row['sale_id'] for row in assembly['rows']))
        adjustment = self.inventory.movements(self.identity,sku,origin='INVENTORY')['rows'][0]
        self.assertEqual(adjustment['counted_quantity'],12)
        self.assertIn('conferência',adjustment['reason'])
        with self.admin() as connection:
            connection.execute('UPDATE erp.products SET name=%s WHERE id=%s',('Nome atual alterado',self.products[0]['id']))
        self.assertGreaterEqual(self.inventory.movements(self.identity,'Nome atual alterado')['total'],8)
        self.assertTrue(all(row['product_name'] == self.products[0]['name'] for row in self.inventory.movements(self.identity,sku)['rows']))

    def test_filters_period_empty_invalid_and_authorization(self):
        self.seed_stock(10)
        sku = self.products[0]['sku']
        self.assertEqual(self.inventory.movements(self.identity,sku,location_id=self.location['id'],origin='PURCHASE',kind='PURCHASE_IN',start=today(),end=today())['total'],1)
        self.assertEqual(self.inventory.movements(self.identity,sku,start=today()-timedelta(days=2),end=today()-timedelta(days=1))['total'],0)
        self.assertEqual(self.inventory.movements(self.identity,"' OR true --")['total'],0)
        self.assertEqual(self.inventory.movements(self.identity,sku,origin='SALE')['summary']['net'],0)
        for filters in ({'origin':'invalid'},{'kind':'invalid'},{'start':today()},{'start':today(),'end':today()-timedelta(days=1)}):
            with self.assertRaises(ServiceError):
                self.inventory.movements(self.identity,**filters)
        with self.assertRaises(AccessDenied):
            self.inventory.movements(None)

    def test_ui_filters_origin_link_and_no_business_side_effect(self):
        purchase = self.seed_stock(10)
        before = self.position()['quantity']
        ui = self.app().run()
        ui.button_group(key='module').set_value('Estoque').run()
        ui.button_group(key='inventory_view').set_value('Movimentações').run()
        self.assertFalse(ui.exception)
        ui.text_input(key='movement_search').set_value(self.products[0]['sku']).run()
        ui.selectbox(key='movement_origin').set_value('PURCHASE').run()
        self.assertFalse(ui.exception)
        self.assertEqual(len(ui.dataframe[0].value),1)
        movement = self.inventory.movements(self.identity,self.products[0]['sku'])['rows'][0]
        ui.selectbox(key='movement_selected').set_value(movement['id']).run()
        ui.button(key='movement_open_purchase').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.session_state['_purchase_selected_focus'],purchase['id'])
        self.assertEqual(self.position()['quantity'],before)
