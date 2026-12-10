from datetime import datetime
from decimal import Decimal

from .exceptions import DuplicateTransactionError, ValidationError
from .models import Transaction


def decimal_from(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must not be a boolean")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, float):
        raise ValidationError(f"{field} must not be created from float")
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        if not value.strip():
            raise ValidationError(f"{field} must not be empty")
        result = Decimal(value.strip())
    else:
        raise ValidationError(f"{field} must be a Decimal, int, or decimal string")

    if not result.is_finite():
        raise ValidationError(f"{field} must be finite")
    return result


def validate_transaction(transaction: Transaction) -> None:
    if not isinstance(transaction, Transaction):
        raise ValidationError("transaction must be a Transaction")
    if not isinstance(transaction.portfolio_id, str) or not transaction.portfolio_id:
        raise ValidationError("portfolio_id is required")
    if not isinstance(transaction.transaction_id, str) or not transaction.transaction_id:
        raise ValidationError("transaction_id is required")
    if not isinstance(transaction.asset_id, str) or not transaction.asset_id:
        raise ValidationError("asset_id is required")
    if (
        not isinstance(transaction.transaction_type, str)
        or transaction.transaction_type not in {"BUY", "SELL"}
    ):
        raise ValidationError("transaction_type must be BUY or SELL")

    quantity = decimal_from(transaction.quantity, "quantity")
    unit_price = decimal_from(transaction.unit_price, "unit_price")
    fee = decimal_from(transaction.fee, "fee")

    if quantity <= 0:
        raise ValidationError("quantity must be greater than 0")
    if unit_price <= 0:
        raise ValidationError("unit_price must be greater than 0")
    if fee < 0:
        raise ValidationError("fee must not be negative")
    validate_currency_code(transaction.currency)
    for field in ("executed_at", "created_at"):
        timestamp = getattr(transaction, field)
        if not isinstance(timestamp, datetime):
            raise ValidationError(f"{field} must be a datetime")
        offset = timestamp.utcoffset()
        if offset is None:
            raise ValidationError(f"{field} must be timezone-aware")
        if offset.total_seconds() != 0:
            raise ValidationError(f"{field} must use UTC")


def validate_currency_code(currency: object) -> None:
    if (
        not isinstance(currency, str)
        or len(currency) not in {3, 4}
        or not currency.isascii()
        or not currency.isalpha()
        or not currency.isupper()
    ):
        raise ValidationError("currency must be a 3- or 4-letter uppercase code")


def ordered_transactions(transactions: list[Transaction]) -> list[Transaction]:
    portfolio_ids: set[str] = set()
    transaction_ids: set[str] = set()
    currencies_by_asset: dict[str, str] = {}

    for transaction in transactions:
        validate_transaction(transaction)
        portfolio_ids.add(transaction.portfolio_id)
        if transaction.transaction_id in transaction_ids:
            raise DuplicateTransactionError(
                f"Duplicate transaction_id: {transaction.transaction_id}"
            )
        transaction_ids.add(transaction.transaction_id)

        currency = currencies_by_asset.setdefault(
            transaction.asset_id,
            transaction.currency,
        )
        if currency != transaction.currency:
            raise ValidationError(
                f"Currency mismatch for {transaction.asset_id}: "
                f"{currency} != {transaction.currency}"
            )

    if len(portfolio_ids) > 1:
        raise ValidationError("transactions must belong to one portfolio")

    return sorted(transactions, key=transaction_sort_key)


def transaction_sort_key(transaction: Transaction) -> tuple[datetime, datetime, str]:
    return transaction.executed_at, transaction.created_at, transaction.transaction_id
