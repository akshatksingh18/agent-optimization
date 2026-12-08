"""Money helpers. All amounts are Decimal, never float."""
from decimal import ROUND_HALF_EVEN, Decimal

CENT = Decimal("0.01")


def round_money(value) -> Decimal:
    """Round to whole cents using banker's rounding."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_EVEN)


def add_tax(amount, rate) -> Decimal:
    return round_money(Decimal(str(amount)) * (1 + Decimal(str(rate))))
