"""Contratos de apresentação: precisão, fuso e preservação dos dados."""
from datetime import date, datetime, timezone
from decimal import Decimal
import unittest
from unittest.mock import patch

from erp.core.formatting import format_decimal, format_date, format_datetime
from erp.ui.tables import display_table


class FormattingTests(unittest.TestCase):
    def test_currency_rounding_sign_and_grouping(self):
        self.assertEqual(format_decimal(Decimal('1250.005')), '1.250,01')
        self.assertEqual(format_decimal(Decimal('-1234567.89')), '-1.234.567,89')
        self.assertEqual(format_decimal(0), '0,00')

    def test_business_date_and_fortaleza_midnight_boundary(self):
        self.assertEqual(format_date(date(2026, 12, 8)), '08/12/2026')
        self.assertEqual(format_date(None), '')
        self.assertEqual(format_datetime(datetime(2026, 12, 8, 1, tzinfo=timezone.utc)),
                         '07/12/2026 22:00:00')
        with self.assertRaises(ValueError):
            format_datetime(datetime(2026, 12, 8))

    def test_table_keeps_decimal_and_date_for_sorting(self):
        amount = Decimal('1250.50')
        day = date(2026, 12, 8)
        with patch('erp.ui.tables.st.dataframe') as render:
            display_table([{'Total (R$)': amount, 'Vencimento': day, 'Estorno': None}])
        self.assertEqual(render.call_args.kwargs["column_config"]["Vencimento"]["type_config"]["format"], "DD/MM/YYYY")
        styled = render.call_args.args[0]
        self.assertEqual(styled.data.iloc[0]['Total (R$)'], amount)
        self.assertEqual(styled.data.iloc[0]['Vencimento'], day)
        html = styled.to_html()
        self.assertIn('1.250,50', html)
        self.assertIn('08/12/2026', html)
