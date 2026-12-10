from decimal import Decimal

from .models import Holding


def cost_basis_for_holding(holding: Holding) -> tuple[Decimal, Decimal]:
    if holding.quantity == Decimal("0"):
        return Decimal("0"), Decimal("0")
    return holding.remaining_cost_basis, holding.average_cost
