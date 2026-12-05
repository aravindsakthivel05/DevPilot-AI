def discount_limit(membership):
    """Return the maximum discount amount for a membership."""
    if membership == "gold":
        return 25
    return 10
