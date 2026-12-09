from datetime import timedelta
from uuid import uuid4

from erp.core.identity import AccessDenied
from erp.core.validation import today
from erp.modules.overview.service import OverviewService
from erp.modules.assembly.service import AssemblyService
from erp.modules.finance.service import FinanceService
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class OverviewTests(SalesFixtures, DatabaseTestCase):
    def overview(self):
        return OverviewService(self.database,[self.email]).summary(self.identity)

    def test_00_empty_and_protected(self):
        self.assertTrue(all(value == 0 for value in self.overview().values()))
        with self.assertRaises(AccessDenied):
            OverviewService(self.database,[]).summary(self.identity)

    def assert_consistent(self):
        data = self.overview()
        self.assertEqual(data['purchases'],self.purchases.page(self.identity,status='DRAFT')['total'])
        self.assertEqual(data['quotes'],self.sales.page(self.identity,status='QUOTE')['total'])
        self.assertEqual(data['deliveries'],self.sales.page(self.identity,status='CONFIRMED')['total'])
        assembly = AssemblyService(self.database,[self.email])
        for key,status in [('assembly_open','OPEN'),('assembly_running','IN_PROGRESS')]:
            self.assertEqual(data[key],assembly.page(self.identity,status=status)['total'])
        finance = FinanceService(self.database,[self.email])
        for key,kind,amount in [('overdue_payable','PAYABLE','payable_amount'),('overdue_receivable','RECEIVABLE','receivable_amount')]:
            result = finance.titles_page(self.identity,kind,'OPEN','OVERDUE')
            self.assertEqual(data[key],result['total'])
            self.assertEqual(data[amount],result['summary']['balance'])
        self.assertEqual(data['low_stock'],self.inventory.stock_page(self.identity,low_only=True)['total'])

    def test_pending_counts_lifecycle_and_reserved_stock(self):
        self.seed_stock(10)
        with self.admin() as connection:
            connection.execute('UPDATE erp.products SET minimum_stock=9 WHERE id=%s',(self.products[0]['id'],))
        before = self.overview()
        purchase = self.purchases.create(self.identity,self.supplier['id'],today(),today(),
            [dict(product_id=self.products[0]['id'],location_id=self.location['id'],quantity=2,unit_cost='10')],uuid4())
        sale = self.sales.create(self.identity,self.customer['id'],today(),today(),self.lines(2),uuid4(),kind='ASSEMBLY',service_fee='50')
        self.assertEqual(self.overview()['quotes'],before['quotes']+1)
        self.confirm(sale)
        data = self.overview()
        self.assertEqual(data['purchases'],before['purchases']+1)
        self.assertEqual(data['assembly_open'],before['assembly_open']+1)
        self.assertEqual(data['low_stock'],before['low_stock']+1)
        self.assert_consistent()
        order = self.sales.detail(self.identity,sale['id'])['assembly']
        AssemblyService(self.database,[self.email]).start(self.identity,order['id'],today(),uuid4())
        self.sales.cancel(self.identity,sale['id'],'Cancelamento para conferência',uuid4(),components_returned=True)
        self.purchases.cancel(self.identity,purchase['id'],'Cancelamento para conferência',uuid4())
        self.assert_consistent()
        self.assertEqual(self.overview()['deliveries'],before['deliveries'])
        with self.admin() as connection:
            connection.execute('UPDATE erp.financial_titles SET due_on=%s WHERE purchase_id IS NOT NULL',(today()-timedelta(days=1),))
            connection.execute('UPDATE erp.products SET active=false WHERE id=%s',(self.products[0]['id'],))
        self.assert_consistent()
        self.assertGreater(self.overview()['overdue_payable'],0)

    def test_ui_shortcuts_clear_selection_preserve_draft(self):
        app = self.app()
        app.session_state['module'] = 'Início'
        app.session_state['_sale_detail_id'] = 99999
        app.session_state['_sale_draft'] = {'sentinel':'preserved'}
        app.run()
        self.assertFalse(app.exception)
        app.button(key='home_quotes').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['module'],'Vendas')
        self.assertEqual(app.session_state['sale_status_filter'],'QUOTE')
        self.assertEqual(app.session_state['_sale_draft'],{'sentinel':'preserved'})
        self.assertNotIn('_sale_detail_id',app.session_state)
        app.session_state['module'] = 'Início'
        app.run().button(key='home_low_stock').click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.session_state['stock_low_only'])
        app.session_state['module'] = 'Início'
        app.run().button(key='home_overdue_payable').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['finance_due_PAYABLE'],'OVERDUE')
