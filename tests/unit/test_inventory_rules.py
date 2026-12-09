import unittest

from erp.core.errors import ServiceError
from erp.modules.inventory.rules import MAX_QUANTITY, count_input


class InventoryRulesTests(unittest.TestCase):
    def test_integer_bounds_and_reason(self):
        self.assertEqual(count_input(MAX_QUANTITY, "  Conferência física  ", 0), "Conferência física")
        self.assertEqual(count_input(0, "Sem diferenças", 10), "Sem diferenças")
        for quantity, reason, revision in (
            (-1, "Contagem", 0), (True, "Contagem", 0), (1.5, "Contagem", 0),
            (MAX_QUANTITY + 1, "Contagem", 0), (0, "xx", 0), (0, None, 0),
            (0, "x" * 501, 0), (0, "Contagem", -1), (0, "Contagem", False),
        ):
            with self.subTest(quantity=quantity, revision=revision), self.assertRaises(ServiceError):
                count_input(quantity, reason, revision)
