"""Pure policy helpers used by the simulated payment service."""
def remaining_after_refund(paid: int, already_refunded: int, requested: int) -> int:
    """Return the balance after a valid refund, otherwise raise ValueError."""
    if paid <= 0 or not 0 <= already_refunded <= paid:
        raise ValueError("Invalid payment balance")
    if requested <= 0 or requested > paid - already_refunded:
        raise ValueError("Refund exceeds available balance")
    return paid - already_refunded - requested
