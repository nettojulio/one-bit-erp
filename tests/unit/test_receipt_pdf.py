from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal
import re
import unittest

from erp.core.errors import ServiceError
from erp.modules.sales.receipt import build_receipt_pdf


def receipt_fixture(count=1):
    return {'sale':{'id':123,'status':'CONFIRMED','kind':'ASSEMBLY','confirmed_at':datetime.now(timezone.utc),
                    'confirmed_on':date(2026,12,8),'due_on':date(2026,12,15),'customer_name':'João & Cia <Cliente>',
                    'service_fee':Decimal('100.00'),'total':Decimal('1250.50')*count+Decimal('100.00'),'cancel_reason':None},
            'title':{'id':12,'status':'OPEN'},
            'items':[{'product_name':'Memória RAM 16 GB com dissipador','product_sku':f'RAM-{i}',
                      'location_name':'Almoxarifado A','quantity':1,'unit_price':Decimal('1250.50'),
                      'line_total':Decimal('1250.50')} for i in range(count)]}


class ReceiptPDFTests(unittest.TestCase):
    def test_confirmed_document_is_pdf_and_does_not_modify_input(self):
        detail = receipt_fixture()
        original = deepcopy(detail)
        result = build_receipt_pdf(detail)
        self.assertTrue(result.startswith(b'%PDF-'))
        self.assertTrue(result.rstrip().endswith(b'%%EOF'))
        self.assertEqual(detail,original)

    def test_unconfirmed_quote_is_rejected(self):
        detail = receipt_fixture()
        detail['sale'].update(status='QUOTE',confirmed_at=None)
        with self.assertRaises(ServiceError):
            build_receipt_pdf(detail)

    def test_cancelled_long_document_splits_into_pages(self):
        detail = receipt_fixture(35)
        detail['sale'].update(status='CANCELLED',cancel_reason='Cancelamento com devolução integral & conferência <interna>.')
        for item in detail['items']:
            item['product_name'] = 'Descrição acentuada de componente '+('X'*170)+' <item> & peça'
            item['location_name'] = 'Local '+('Estoque '*24)
        result = build_receipt_pdf(detail)
        self.assertGreater(len(re.findall(rb'/Type\s*/Page\b',result)),1)
