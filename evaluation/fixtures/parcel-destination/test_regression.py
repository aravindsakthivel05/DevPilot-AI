import unittest

from parcel_fixture.api import shipping_quote


class DestinationRegression(unittest.TestCase):
    def test_positive_weight_rejects_unsupported_destination(self):
        with self.assertRaisesRegex(ValueError, "^Unsupported destination$"):
            shipping_quote(2, "offshore")
