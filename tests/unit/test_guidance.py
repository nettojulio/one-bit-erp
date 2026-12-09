import unittest
from unittest.mock import patch

from erp.ui.guidance import purchase_guidance, sale_guidance, assembly_guidance, title_guidance
from erp.ui.tables import open_table_record


class GuidanceTests(unittest.TestCase):
    def test_table_selection_opens_only_a_valid_current_row(self):
        for selection in ([],[-1],[2],[True],[0,1]):
            state = {'grid':{'selection':{'rows':selection}}}
            with patch('erp.ui.tables.st.session_state',state):
                open_table_record('grid',(10,20),'selected')
            self.assertNotIn('selected',state)
        state = {'grid':{'selection':{'rows':[1]}}}
        with patch('erp.ui.tables.st.session_state',state):
            open_table_record('grid',(10,20),'sale_selected','_sale_detail_id')
        self.assertEqual((state['sale_selected'],state['_sale_detail_id']),(20,20))

    def test_guidance_distinguishes_delivery_payment_and_assembly(self):
        title = {'status':'OPEN','kind':'RECEIVABLE'}
        sale = {'status':'CONFIRMED'}
        self.assertIn('inicie',sale_guidance(sale,{'status':'OPEN'},title))
        self.assertIn('conclua',sale_guidance(sale,{'status':'IN_PROGRESS'},title))
        self.assertIn('registre a entrega',sale_guidance(sale,{'status':'COMPLETED'},title))
        self.assertIn('recebimento',sale_guidance({'status':'DELIVERED'},None,title))
        self.assertIn('recebimento concluídos',sale_guidance({'status':'DELIVERED'},None,{'status':'SETTLED'}))
        self.assertIn('ausente',sale_guidance({'status':'DELIVERED'},None,None))
        self.assertIn('cancelada',sale_guidance({'status':'CANCELLED'},None,None))
        self.assertIn('confirme a venda',sale_guidance({'status':'QUOTE'},None,None))
        self.assertIn('recebimento integral',purchase_guidance({'status':'DRAFT'},None))
        self.assertIn('ausente',purchase_guidance({'status':'RECEIVED'},None))
        self.assertIn('pagamento',purchase_guidance({'status':'RECEIVED'},{'status':'OPEN'}))
        self.assertIn('justificativa',title_guidance({'status':'SETTLED'}))
        self.assertIn('venda entregue',assembly_guidance({'status':'COMPLETED','sale_status':'DELIVERED'}))
