def shipping_fee(subtotal):
    """Return the delivery charge for a nonnegative whole-dollar subtotal.

    Orders at or above 50 qualify for free shipping.

    >>> shipping_fee(10)
    5
    >>> shipping_fee(100)
    0
    """
    return 0 if subtotal >= 50 else 5
