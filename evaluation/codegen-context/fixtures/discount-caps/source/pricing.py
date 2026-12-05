from rules import discount_limit


def invoice_total(subtotal, discount, membership):
    """Apply a membership discount and return the invoice total."""
    limit = discount_limit(membership)
    applied = max(discount, limit)
    return round(subtotal - applied, 2)
