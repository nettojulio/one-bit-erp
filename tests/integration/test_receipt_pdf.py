from uuid import uuid4
from unittest.mock import patch

from erp.core.errors import ServiceError
from erp.core.identity import AccessDenied
from erp.modules.sales.receipt import build_receipt_pdf
from tests.support.database import DatabaseTestCase
from tests.support.sales import SalesFixtures


class ReceiptPDFIntegrationTests(SalesFixtures,DatabaseTestCase):
    def test_authorization_snapshot_and_no_commercial_effect(self):
        sale = self.quote()
        with self.assertRaises(AccessDenied):
            self.sales.receipt_pdf(None,sale['id'])
        with self.assertRaises(ServiceError):
            self.sales.receipt_pdf(self.identity,sale['id'])
        self.seed_stock(10)
        self.confirm(sale)
        before = self.sales.detail(self.identity,sale['id'])
        quantity = self.position()['quantity']
        with self.admin() as connection:
            connection.execute('UPDATE erp.products SET name=%s,sale_price=9999 WHERE id=%s',('Nome atual diferente',self.products[0]['id']))
        with patch('erp.modules.sales.receipt.build_receipt_pdf',wraps=build_receipt_pdf) as render:
            document = self.sales.receipt_pdf(self.identity,sale['id'])
            self.assertEqual(render.call_args.args[0]['items'],before['items'])
        self.assertTrue(document.startswith(b'%PDF-'))
        self.assertEqual(self.position()['quantity'],quantity)
        self.assertEqual(self.sales.detail(self.identity,sale['id']),before)
        self.sales.cancel(self.identity,sale['id'],'Cancelamento de conferência',uuid4())
        self.assertTrue(self.sales.receipt_pdf(self.identity,sale['id']).startswith(b'%PDF-'))
