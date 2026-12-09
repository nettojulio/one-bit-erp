import unittest

from erp.core.errors import ServiceError
from erp.modules.sales.rules import normalize_sale_items


class SaleRulesTests(unittest.TestCase):
    def test_quantities_prices_duplicates_and_total(self):
        item = dict(product_id=1,location_id=1,quantity=1,unit_price="2.50")
        for changes in ({"quantity":0},{"quantity":True},{"quantity":1.5},{"unit_price":"0"},
                        {"unit_price":"-1"},{"unit_price":"NaN"},{"unit_price":"1.001"},
                        {"unit_price":"1000000000000"},{"product_id":None}):
            with self.subTest(changes=changes),self.assertRaises(ServiceError):
                normalize_sale_items([{**item,**changes}])
        for items in ([],[item,item],[{**item,"quantity":2147483647,"unit_price":"999999999999.99"}]):
            with self.assertRaises(ServiceError):
                normalize_sale_items(items)
        self.assertEqual(str(normalize_sale_items([{**item,"unit_price":"2,50"}])[0]["unit_price"]),"2.50")
