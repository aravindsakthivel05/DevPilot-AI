from pricing import invoice_total


def test_discount_below_cap_is_preserved():
    assert invoice_total(50, 4, "basic") == 46


def test_discount_above_cap_is_limited_for_each_membership():
    assert invoice_total(50, 20, "basic") == 40
    assert invoice_total(50, 30, "gold") == 25
