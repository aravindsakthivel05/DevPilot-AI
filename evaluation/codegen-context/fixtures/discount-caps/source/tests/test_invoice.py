from pricing import invoice_total


def test_quote_at_cap():
    assert invoice_total(50, 10, "basic") == 40


def test_gold_quote_at_cap():
    assert invoice_total(50, 25, "gold") == 25
