from decimal import Decimal

from .exceptions import ValidationError
from .models import Holding, Transaction
from .transactions import decimal_from, ordered_transactions
from .exceptions import InsufficientHoldingError


ZERO = Decimal("0")


def realized_pnl_by_transaction(
    transactions: list[Transaction],
) -> dict[str, Decimal]:
    holdings: dict[str, Holding] = {}
    realized: dict[str, Decimal] = {}

    for transaction in ordered_transactions(transactions):
        quantity = decimal_from(transaction.quantity, "quantity")
        unit_price = decimal_from(transaction.unit_price, "unit_price")
        fee = decimal_from(transaction.fee, "fee")
        holding = holdings.get(
            transaction.asset_id,
            Holding(
                transaction.asset_id,
                ZERO,
                ZERO,
                ZERO,
                transaction.currency,
            ),
        )

        if transaction.transaction_type == "BUY":
            purchase_cost = (
                quantity * unit_price
                + fee
            )
            new_quantity = holding.quantity + quantity
            cost_basis = holding.remaining_cost_basis + purchase_cost
            holdings[transaction.asset_id] = Holding(
                transaction.asset_id,
                new_quantity,
                cost_basis,
                cost_basis / new_quantity,
                transaction.currency,
            )
        else:
            if quantity > holding.quantity:
                raise InsufficientHoldingError(
                    f"Sell quantity exceeds holding for {transaction.asset_id}"
                )
            disposed_cost = holding.average_cost * quantity
            net_sale_proceeds = (
                quantity * unit_price
                - fee
            )
            pnl = net_sale_proceeds - disposed_cost
            realized[transaction.transaction_id] = pnl
            remaining_quantity = holding.quantity - quantity
            cost_basis = (
                ZERO
                if remaining_quantity == ZERO
                else holding.remaining_cost_basis - disposed_cost
            )
            holdings[transaction.asset_id] = Holding(
                transaction.asset_id,
                remaining_quantity,
                cost_basis,
                cost_basis / remaining_quantity
                if remaining_quantity > ZERO
                else ZERO,
                transaction.currency,
            )

    return realized


def unrealized_pnl(
    holding: Holding,
    latest_price: object,
) -> tuple[Decimal, Decimal]:
    price = decimal_from(latest_price, "latest_price")
    if price <= ZERO:
        raise ValidationError("latest_price must be greater than 0")

    market_value = holding.quantity * price
    pnl = market_value - holding.remaining_cost_basis
    percentage = (
        pnl / holding.remaining_cost_basis * Decimal("100")
        if holding.remaining_cost_basis != ZERO
        else Decimal("0")
    )
    return pnl, percentage
