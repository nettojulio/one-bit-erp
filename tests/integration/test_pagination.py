"""Registros além do antigo limite, páginas estáveis e navegação real."""
from uuid import uuid4

from erp.core.errors import ServiceError
from erp.core.identity import AccessDenied
from erp.core.validation import today
from erp.modules.assembly.service import AssemblyService
from erp.modules.finance.service import FinanceService
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class PaginationIntegrationTests(SalesFixtures, DatabaseTestCase):
    def test_purchase_and_sale_filters_find_records_beyond_500(self):
        sale = self.quote()
        purchase = self.purchases.create(self.identity,self.supplier['id'],today(),today(),
            [dict(product_id=self.products[0]['id'],location_id=self.location['id'],quantity=1,unit_cost='10.00')],uuid4())
        # Volume exclusivo deste banco temporário; não executa operações no ERP/HML.
        with self.admin() as connection:
            connection.execute("INSERT INTO erp.sales(request_key,payload_hash,customer_id,customer_name,quoted_on,due_on,total,created_by) "
                "SELECT gen_random_uuid(),s.payload_hash,s.customer_id,'Volume recente',s.quoted_on,s.due_on,s.total,s.created_by "
                "FROM erp.sales s CROSS JOIN generate_series(1,525) WHERE s.id=%s",(sale['id'],))
            connection.execute("INSERT INTO erp.purchases(request_key,payload_hash,supplier_id,supplier_name,ordered_on,due_on,total,created_by) "
                "SELECT gen_random_uuid(),p.payload_hash,p.supplier_id,'Volume recente',p.ordered_on,p.due_on,p.total,p.created_by "
                "FROM erp.purchases p CROSS JOIN generate_series(1,525) WHERE p.id=%s",(purchase['id'],))
        for service,record,party in ((self.sales,sale,self.customer),(self.purchases,purchase,self.supplier)):
            with self.subTest(service=type(service).__name__):
                self.assertNotIn(record['id'],[row['id'] for row in service.list(self.identity)])
                result = service.page(self.identity,party['name'])
                self.assertEqual([row['id'] for row in result['rows']],[record['id']])
                self.assertEqual(service.page(self.identity,str(record['id']))['rows'][0]['id'],record['id'])
                pages = [service.page(self.identity,'Volume recente',page=n,page_size=25) for n in range(1,22)]
                ids = [row['id'] for page in pages for row in page['rows']]
                self.assertEqual(len(ids),525)
                self.assertEqual(len(set(ids)),525)
                self.assertEqual(ids,sorted(ids,reverse=True))
                self.assertTrue(all(page['total'] == 525 for page in pages))
                self.assertEqual(service.page(self.identity,'Volume recente',page=999)['page'],21)
                empty = service.page(self.identity,"' OR true --")
                self.assertEqual((empty['rows'],empty['total'],empty['page']),([],0,1))

    def test_catalog_pages_filters_and_summary(self):
        service = self.service.for_entity('customers')
        prefix = uuid4().hex
        with self.admin() as connection:
            connection.execute("INSERT INTO erp.customers(name,active,created_by) SELECT %s||n::text,n%%2=0,%s FROM generate_series(1,53) n",(prefix,self.customer["created_by"]))
        page = service.page(self.identity,prefix,page=2)
        self.assertEqual((page['total'],len(page['rows']),page['pages']),(53,25,3))
        self.assertEqual(page['summary'],{'active':26,'inactive':27})
        active = service.page(self.identity,prefix,active_only=True,page=2)
        self.assertEqual((active['total'],len(active['rows'])),(26,1))

    def test_stock_location_filter_precedes_pagination_and_totals(self):
        self.seed_stock(10)
        other = self.service.save(self.identity,'stock_locations',dict(name=uuid4().hex,active=True))
        purchase = self.purchases.create(self.identity,self.supplier['id'],today(),today(),
            [dict(product_id=self.products[0]['id'],location_id=other['id'],quantity=7,unit_cost='10.00')],uuid4())
        self.purchases.receive(self.identity,purchase['id'],today(),uuid4())
        result = self.inventory.stock_page(self.identity,self.products[0]['sku'],other['name'],page_size=1)
        self.assertEqual((result['total'],result['rows'][0]['location_id']),(1,other['id']))
        result = self.inventory.stock_page(self.identity,self.products[0]['sku'],page_size=1)
        self.assertEqual(result['summary']['quantity'],17)
        self.assertEqual(result['total'],2)
        history = self.inventory.history_page(self.identity,self.products[0]["id"],page=999,page_size=1)
        self.assertEqual((history['rows'],history['page']),([],1))

    def test_assembly_finance_and_history_use_same_page_contract(self):
        purchase = self.seed_stock(10)
        sale = self.sales.create(self.identity,self.customer['id'],today(),today(),self.lines(),uuid4(),kind='ASSEMBLY',service_fee='50.00')
        self.confirm(sale)
        assembly = AssemblyService(self.database,[self.email])
        result = assembly.page(self.identity,self.customer['name'],'OPEN',page_size=1)
        self.assertEqual((result['total'],result['summary']['OPEN']),(1,1))
        self.assertEqual(assembly.page(self.identity,self.customer['name'],'COMPLETED')['total'],0)
        finance = FinanceService(self.database,[self.email])
        title = self.purchases.detail(self.identity,purchase['id'])['title']
        result = finance.titles_page(self.identity,'PAYABLE','OPEN',page_size=1)
        self.assertGreaterEqual(result['total'],1)
        self.assertGreaterEqual(result['summary']['balance'],title['amount'])
        position = self.inventory.position(self.identity,self.products[0]['id'],self.location['id'])
        count = self.inventory.count(self.identity,self.products[0]['id'],self.location['id'],10,'Conferência isolada',position['revision'],uuid4())
        history = self.inventory.history_page(self.identity,self.products[0]['id'],page_size=1)
        self.assertEqual(history['rows'][0]['id'],count['id'])

    def test_ui_next_previous_filter_reset_and_return_from_old_record(self):
        prefix = uuid4().hex
        with self.admin() as connection:
            connection.execute("INSERT INTO erp.customers(name,active,created_by) SELECT %s||n::text,true,%s FROM generate_series(1,53) n",(prefix,self.customer["created_by"]))
        ui = self.app().run()
        ui.text_input(key='search_customers').set_value(prefix).run()
        ui.button(key='catalog_customers_next').click().run()
        self.assertFalse(ui.exception)
        self.assertEqual(ui.session_state['catalog_customers_page'],2)
        selected = int(ui.dataframe[0].value.iloc[0]['ID'])
        ui.selectbox(key='record_customers').set_value(selected).run()
        self.assertFalse(ui.exception)
        ui.button(key='record_customers_back').click().run()
        self.assertEqual(ui.session_state['catalog_customers_page'],2)
        ui.text_input(key='search_customers').set_value(prefix+'1').run()
        self.assertEqual(ui.session_state['catalog_customers_page'],1)
        self.assertTrue(ui.button(key='catalog_customers_previous').disabled)
        self.assertTrue(ui.button(key='catalog_customers_next').disabled)
        self.assertFalse(ui.exception)

    def test_invalid_page_limits_rejected_and_authorization_preserved(self):
        for page,size in ((0,25),(-1,25),(True,25),(1,0),(1,501),(1,True)):
            with self.assertRaises(ServiceError):
                self.sales.page(self.identity,page=page,page_size=size)
        with self.assertRaises(AccessDenied):
            self.sales.page(None)
