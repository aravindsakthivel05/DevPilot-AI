import unittest

from parcel_fixture.api import shipping_quote


class QuoteTests(unittest.TestCase):
    def test_domestic_quote_preserves_minimum(self):
        self.assertEqual(shipping_quote(1, "domestic"), {"currency": "USD", "amount": 10.0})

    def test_international_quote_uses_higher_rate(self):
        self.assertEqual(shipping_quote(2, "international"), {"currency": "USD", "amount": 24.0})

    def test_nonpositive_weight_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Weight must be positive"):
            shipping_quote(0, "domestic")
