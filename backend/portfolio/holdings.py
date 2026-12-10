from decimal import Decimal

from .exceptions import InsufficientHoldingError
from .models import Holding, Transaction
from .transactions import decimal_from, ordered_transactions


ZERO = Decimal("0")


def calculate_holdings(
    transactions: list[Transaction],
) -> dict[str, Holding]:
    holdings: dict[str, Holding] = {}
    for transaction in ordered_transactions(transactions):
        quantity = decimal_from(transaction.quantity, "quantity")
        unit_price = decimal_from(transaction.unit_price, "unit_price")
        fee = decimal_from(transaction.fee, "fee")
        holding = holdings.get(
            transaction.asset_id,
            Holding(
                asset_id=transaction.asset_id,
                quantity=ZERO,
                remaining_cost_basis=ZERO,
                average_cost=ZERO,
                currency=transaction.currency,
            ),
        )

        if transaction.transaction_type == "BUY":
            purchase_cost = (
                quantity * unit_price
                + fee
            )
            new_quantity = holding.quantity + quantity
            new_cost_basis = holding.remaining_cost_basis + purchase_cost
            average_cost = new_cost_basis / new_quantity
            holdings[transaction.asset_id] = Holding(
                asset_id=transaction.asset_id,
                quantity=new_quantity,
                remaining_cost_basis=new_cost_basis,
                average_cost=average_cost,
                currency=transaction.currency,
            )
        else:
            if quantity > holding.quantity:
                raise InsufficientHoldingError(
                    f"Sell quantity exceeds holding for {transaction.asset_id}"
                )
            disposed_cost = holding.average_cost * quantity
            remaining_quantity = holding.quantity - quantity
            remaining_cost_basis = (
                ZERO
                if remaining_quantity == ZERO
                else holding.remaining_cost_basis - disposed_cost
            )
            average_cost = (
                remaining_cost_basis / remaining_quantity
                if remaining_quantity > ZERO
                else ZERO
            )
            holdings[transaction.asset_id] = Holding(
                asset_id=transaction.asset_id,
                quantity=remaining_quantity,
                remaining_cost_basis=remaining_cost_basis,
                average_cost=average_cost,
                currency=transaction.currency,
            )

    return holdings
