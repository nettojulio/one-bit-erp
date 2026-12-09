from datetime import timedelta
import unittest

from erp.core.validation import today
from erp.core.validation import validate_dates
from erp.modules.purchases.rules import normalize_items
from erp.core.errors import ServiceError


class PurchaseRulesTests(unittest.TestCase):
    def test_invalid_quantities_costs_and_duplicates(self):
        valid = dict(product_id=1,location_id=1,quantity=1,unit_cost="1.00")
        for changes in ({"quantity":0},{"quantity":-1},{"quantity":True},{"quantity":1.5},
                        {"unit_cost":"0"},{"unit_cost":"NaN"},{"unit_cost":"1.001"},
                        {"unit_cost":"1000000000000"},{"product_id":None},{"location_id":0}):
            with self.subTest(changes=changes),self.assertRaises(ServiceError):
                normalize_items([{**valid,**changes}])
        with self.assertRaises(ServiceError):
            normalize_items([valid,valid])
        with self.assertRaises(ServiceError):
            normalize_items([])

    def test_dates_and_total_limit(self):
        with self.assertRaises(ServiceError):
            validate_dates(today()+timedelta(days=1),today()+timedelta(days=1))
        with self.assertRaises(ServiceError):
            validate_dates(today(),today()-timedelta(days=1))
        with self.assertRaises(ServiceError):
            normalize_items([dict(product_id=1,location_id=1,quantity=2,unit_cost="999999999999.99")])
