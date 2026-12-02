import unittest
from demo.shipping import shipping_fee


class ShippingTests(unittest.TestCase):
    def test_small_order(self):
        self.assertEqual(shipping_fee(8), 5)

    def test_large_order(self):
        self.assertEqual(shipping_fee(92), 0)
