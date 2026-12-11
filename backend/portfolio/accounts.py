"""Portfolio CRUD and atomic portfolio-plus-ledger trade repositories."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from threading import RLock
from typing import Mapping, Protocol

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from .exceptions import (
    ConcurrentPortfolioUpdate,
    DuplicateTransactionError,
    InsufficientCashError,
    PortfolioAlreadyExists,
    PortfolioStateConflict,
    ValidationError,
)
from .holdings import calculate_holdings
from .models import Holding, PortfolioAccount, Transaction
from .transactions import decimal_from, validate_currency_code, validate_transaction


class PortfolioAccountRepository(Protocol):
    def create_portfolio(
        self,
        portfolio_id: str,
        name: str,
        currency: str,
        initial_cash: Decimal,
        owner_id: str | None = None,
    ) -> PortfolioAccount: ...

    def get_portfolio(self, portfolio_id: str) -> PortfolioAccount: ...

    def list_portfolios(self) -> list[PortfolioAccount]: ...

    def rename_portfolio(self, portfolio_id: str, name: str) -> PortfolioAccount: ...

    def delete_portfolio(self, portfolio_id: str) -> None: ...

    def add(self, transaction: Transaction) -> Transaction: ...

    def apply_transaction(self, transaction: Transaction) -> Transaction: ...

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]: ...


def _validate_portfolio_input(
    portfolio_id: str,
    name: str,
    currency: str,
    initial_cash: object,
    owner_id: str | None = None,
) -> Decimal:
    if not isinstance(portfolio_id, str) or not portfolio_id.strip():
        raise ValidationError("portfolio_id is required")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("portfolio name is required")
    validate_currency_code(currency)
    if owner_id is not None and (
        not isinstance(owner_id, str) or not owner_id.strip()
    ):
        raise ValidationError("owner_id must be a non-empty string")
    cash = decimal_from(initial_cash, "initial_cash")
    if cash < 0:
        raise ValidationError("initial_cash must not be negative")
    return cash


class InMemoryPortfolioAccountRepository:
    """Thread-safe local repository; its lock is not evidence of AWS behavior."""

    def __init__(self) -> None:
        self._portfolios: dict[str, PortfolioAccount] = {}
        self._transactions: dict[str, dict[str, Transaction]] = {}
        self._lock = RLock()

    def create_portfolio(
        self,
        portfolio_id: str,
        name: str,
        currency: str = "USD",
        initial_cash: Decimal = Decimal("0"),
        owner_id: str | None = None,
    ) -> PortfolioAccount:
        cash = _validate_portfolio_input(
            portfolio_id, name, currency, initial_cash, owner_id
        )
        with self._lock:
            if portfolio_id in self._portfolios:
                raise PortfolioAlreadyExists("portfolio already exists")
            portfolio = PortfolioAccount(
                portfolio_id.strip(), name.strip(), currency, cash, {}, 0,
                owner_id.strip() if owner_id is not None else None,
            )
            self._portfolios[portfolio.portfolio_id] = portfolio
            self._transactions[portfolio.portfolio_id] = {}
            return deepcopy(portfolio)

    def get_portfolio(self, portfolio_id: str) -> PortfolioAccount:
        with self._lock:
            if portfolio_id not in self._portfolios:
                raise KeyError(portfolio_id)
            return deepcopy(self._portfolios[portfolio_id])

    def list_portfolios(self) -> list[PortfolioAccount]:
        with self._lock:
            return deepcopy(list(self._portfolios.values()))

    def rename_portfolio(self, portfolio_id: str, name: str) -> PortfolioAccount:
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("portfolio name is required")
        with self._lock:
            current = self._portfolios.get(portfolio_id)
            if current is None:
                raise KeyError(portfolio_id)
            updated = PortfolioAccount(
                current.portfolio_id,
                name.strip(),
                current.currency,
                current.cash_balance,
                current.holdings,
                current.version,
                current.owner_id,
            )
            self._portfolios[portfolio_id] = updated
            return deepcopy(updated)

    def delete_portfolio(self, portfolio_id: str) -> None:
        with self._lock:
            current = self._portfolios.get(portfolio_id)
            if current is None:
                raise KeyError(portfolio_id)
            if current.version or self._transactions[portfolio_id]:
                raise PortfolioStateConflict(
                    "portfolio with transaction history cannot be deleted"
                )
            del self._portfolios[portfolio_id]
            del self._transactions[portfolio_id]

    def add(self, transaction: Transaction) -> Transaction:
        return self.apply_transaction(transaction)

    def apply_transaction(self, transaction: Transaction) -> Transaction:
        validate_transaction(transaction)
        with self._lock:
            current = self._portfolios.get(transaction.portfolio_id)
            if current is None:
                raise KeyError(transaction.portfolio_id)
            if transaction.currency != current.currency:
                raise ValidationError("transaction currency must match portfolio currency")
            ledger = self._transactions[transaction.portfolio_id]
            if transaction.transaction_id in ledger:
                raise DuplicateTransactionError(
                    f"Duplicate transaction_id: {transaction.transaction_id}"
                )
            holdings = calculate_holdings([*ledger.values(), transaction])
            open_holdings = {
                asset_id: holding
                for asset_id, holding in holdings.items()
                if holding.quantity > 0
            }
            gross = transaction.quantity * transaction.unit_price
            if transaction.transaction_type == "BUY":
                debit = gross + transaction.fee
                if debit > current.cash_balance:
                    raise InsufficientCashError("insufficient portfolio cash")
                cash = current.cash_balance - debit
            else:
                proceeds = gross - transaction.fee
                if proceeds < 0:
                    raise ValidationError("sell fee exceeds gross proceeds")
                cash = current.cash_balance + proceeds
            ledger[transaction.transaction_id] = transaction
            self._portfolios[transaction.portfolio_id] = PortfolioAccount(
                current.portfolio_id,
                current.name,
                current.currency,
                cash,
                open_holdings,
                current.version + 1,
                current.owner_id,
            )
            return transaction

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]:
        with self._lock:
            if portfolio_id is None:
                result = [
                    transaction
                    for ledger in self._transactions.values()
                    for transaction in ledger.values()
                ]
            else:
                result = list(self._transactions.get(portfolio_id, {}).values())
            if asset_id is not None:
                result = [row for row in result if row.asset_id == asset_id]
            return deepcopy(result)


class DynamoDBPortfolioAccountRepository:
    """Atomic portfolio and ledger repository using a version-guarded transaction.

    Portfolios use the shared ``portfolio_id`` partition key. The portfolio item
    stores name, currency, cash_balance, holdings, and version. Transactions use
    the shared ``portfolio_id`` / ``transaction_id`` key pair.
    """

    def __init__(
        self,
        client: object,
        portfolios_table: str = "Portfolios",
        transactions_table: str = "Transactions",
    ) -> None:
        self.client = client
        self.portfolios_table = portfolios_table
        self.transactions_table = transactions_table
        self._serializer = TypeSerializer()
        self._deserializer = TypeDeserializer()

    def create_portfolio(
        self,
        portfolio_id: str,
        name: str,
        currency: str = "USD",
        initial_cash: Decimal = Decimal("0"),
        owner_id: str | None = None,
    ) -> PortfolioAccount:
        cash = _validate_portfolio_input(
            portfolio_id, name, currency, initial_cash, owner_id
        )
        item = {
            "portfolio_id": portfolio_id.strip(),
            "name": name.strip(),
            "currency": currency,
            "cash_balance": cash,
            "holdings": {},
            "version": 0,
        }
        if owner_id is not None:
            item["owner_id"] = owner_id.strip()
        try:
            self.client.put_item(
                TableName=self.portfolios_table,
                Item=self._serialize_map(item),
                ConditionExpression="attribute_not_exists(portfolio_id)",
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise PortfolioAlreadyExists("portfolio already exists") from error
            raise
        return self.get_portfolio(portfolio_id.strip())

    def get_portfolio(self, portfolio_id: str) -> PortfolioAccount:
        response = self.client.get_item(
            TableName=self.portfolios_table,
            Key={"portfolio_id": {"S": portfolio_id}},
            ConsistentRead=True,
        )
        item = response.get("Item")
        if not item:
            raise KeyError(portfolio_id)
        value = self._deserialize_map(item)
        holdings = {
            asset_id: Holding(
                asset_id=asset_id,
                quantity=position["quantity"],
                remaining_cost_basis=position["remaining_cost_basis"],
                average_cost=position["average_cost"],
                currency=position["currency"],
            )
            for asset_id, position in value.get("holdings", {}).items()
        }
        return PortfolioAccount(
            portfolio_id=value["portfolio_id"],
            name=value["name"],
            currency=value["currency"],
            cash_balance=value["cash_balance"],
            holdings=holdings,
            version=int(value["version"]),
            owner_id=value.get("owner_id"),
        )

    def list_portfolios(self) -> list[PortfolioAccount]:
        response = self.client.scan(
            TableName=self.portfolios_table,
            ConsistentRead=True,
        )
        items = response.get("Items", [])
        while response.get("LastEvaluatedKey"):
            response = self.client.scan(
                TableName=self.portfolios_table,
                ConsistentRead=True,
                ExclusiveStartKey=response["LastEvaluatedKey"],
            )
            items.extend(response.get("Items", []))
        return [
            self._account_from_item(self._deserialize_map(item)) for item in items
        ]

    def rename_portfolio(self, portfolio_id: str, name: str) -> PortfolioAccount:
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("portfolio name is required")
        try:
            self.client.update_item(
                TableName=self.portfolios_table,
                Key={"portfolio_id": {"S": portfolio_id}},
                UpdateExpression="SET #name = :name",
                ExpressionAttributeNames={"#name": "name"},
                ExpressionAttributeValues={":name": {"S": name.strip()}},
                ConditionExpression="attribute_exists(portfolio_id)",
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise KeyError(portfolio_id) from error
            raise
        return self.get_portfolio(portfolio_id)

    def delete_portfolio(self, portfolio_id: str) -> None:
        try:
            self.client.delete_item(
                TableName=self.portfolios_table,
                Key={"portfolio_id": {"S": portfolio_id}},
                ConditionExpression=(
                    "attribute_exists(portfolio_id) AND #version = :zero "
                    "AND size(#holdings) = :zero"
                ),
                ExpressionAttributeNames={
                    "#version": "version",
                    "#holdings": "holdings",
                },
                ExpressionAttributeValues={":zero": {"N": "0"}},
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
            try:
                self.get_portfolio(portfolio_id)
            except KeyError:
                raise KeyError(portfolio_id) from error
            raise PortfolioStateConflict(
                "portfolio with transaction history cannot be deleted"
            ) from error

    def add(self, transaction: Transaction) -> Transaction:
        return self.apply_transaction(transaction)

    def apply_transaction(self, transaction: Transaction) -> Transaction:
        validate_transaction(transaction)
        account = self.get_portfolio(transaction.portfolio_id)
        if transaction.currency != account.currency:
            raise ValidationError("transaction currency must match portfolio currency")
        gross = transaction.quantity * transaction.unit_price
        if transaction.transaction_type == "BUY":
            debit = gross + transaction.fee
            if debit > account.cash_balance:
                raise InsufficientCashError("insufficient portfolio cash")
            next_cash = account.cash_balance - debit
        else:
            proceeds = gross - transaction.fee
            if proceeds < 0:
                raise ValidationError("sell fee exceeds gross proceeds")
            next_cash = account.cash_balance + proceeds

        next_holdings = calculate_holdings(
            [*self.list(transaction.portfolio_id), transaction]
        )
        open_holdings = {
            asset_id: holding
            for asset_id, holding in next_holdings.items()
            if holding.quantity > 0
        }
        update_values = {
            ":cash": next_cash,
            ":holdings": {
                asset_id: {
                    "quantity": holding.quantity,
                    "remaining_cost_basis": holding.remaining_cost_basis,
                    "average_cost": holding.average_cost,
                    "currency": holding.currency,
                }
                for asset_id, holding in open_holdings.items()
            },
            ":expected_version": account.version,
            ":next_version": account.version + 1,
        }
        transaction_item = {
            "portfolio_id": transaction.portfolio_id,
            "transaction_id": transaction.transaction_id,
            "asset_id": transaction.asset_id,
            "transaction_type": transaction.transaction_type,
            "quantity": transaction.quantity,
            "unit_price": transaction.unit_price,
            "fee": transaction.fee,
            "currency": transaction.currency,
            "executed_at": _utc_timestamp(transaction.executed_at),
            "created_at": _utc_timestamp(transaction.created_at),
        }
        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.portfolios_table,
                            "Key": {"portfolio_id": {"S": transaction.portfolio_id}},
                            "UpdateExpression": (
                                "SET #cash = :cash, #holdings = :holdings, "
                                "#version = :next_version"
                            ),
                            "ExpressionAttributeNames": {
                                "#cash": "cash_balance",
                                "#holdings": "holdings",
                                "#version": "version",
                            },
                            "ExpressionAttributeValues": {
                                ":cash": self._serializer.serialize(next_cash),
                                ":holdings": self._serializer.serialize(
                                    update_values[":holdings"]
                                ),
                                ":expected_version": self._serializer.serialize(
                                    account.version
                                ),
                                ":next_version": self._serializer.serialize(
                                    account.version + 1
                                ),
                            },
                            "ConditionExpression": (
                                "attribute_exists(portfolio_id) AND "
                                "#version = :expected_version"
                            ),
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.transactions_table,
                            "Item": self._serialize_map(transaction_item),
                            "ConditionExpression": (
                                "attribute_not_exists(transaction_id)"
                            ),
                        }
                    },
                ]
            )
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code != "TransactionCanceledException":
                raise
            reasons = error.response.get("CancellationReasons") or []
            retryable_codes = {
                None,
                "None",
                "ConditionalCheckFailed",
                "TransactionConflict",
            }
            if any(reason.get("Code") not in retryable_codes for reason in reasons):
                raise
            if self._get_transaction_item(
                transaction.portfolio_id,
                transaction.transaction_id,
            ) is not None:
                raise DuplicateTransactionError(
                    f"Duplicate transaction_id: {transaction.transaction_id}"
                ) from error
            raise ConcurrentPortfolioUpdate(
                "portfolio changed during trade; retry with the same transaction_id"
            ) from error
        return transaction

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]:
        if portfolio_id is None:
            raise ValueError("portfolio_id is required for a DynamoDB query")
        request: dict[str, object] = {
            "TableName": self.transactions_table,
            "KeyConditionExpression": "#pid = :pid",
            "ExpressionAttributeNames": {"#pid": "portfolio_id"},
            "ExpressionAttributeValues": {":pid": {"S": portfolio_id}},
            "ConsistentRead": True,
        }
        result: list[Transaction] = []
        while True:
            response = self.client.query(**request)
            for raw in response.get("Items", []):
                row = self._deserialize_map(raw)
                transaction = Transaction(
                    portfolio_id=row["portfolio_id"],
                    transaction_id=row["transaction_id"],
                    asset_id=row["asset_id"],
                    transaction_type=row["transaction_type"],
                    quantity=row["quantity"],
                    unit_price=row["unit_price"],
                    fee=row["fee"],
                    currency=row["currency"],
                    executed_at=_parse_utc(row["executed_at"]),
                    created_at=_parse_utc(row["created_at"]),
                )
                validate_transaction(transaction)
                if asset_id is None or transaction.asset_id == asset_id:
                    result.append(transaction)
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                return result
            request["ExclusiveStartKey"] = last_key

    def _get_transaction_item(
        self,
        portfolio_id: str,
        transaction_id: str,
    ) -> Mapping[str, object] | None:
        response = self.client.get_item(
            TableName=self.transactions_table,
            Key={
                "portfolio_id": {"S": portfolio_id},
                "transaction_id": {"S": transaction_id},
            },
            ConsistentRead=True,
        )
        return response.get("Item")

    def _serialize_map(self, values: Mapping[str, object]) -> dict[str, object]:
        return {key: self._serializer.serialize(value) for key, value in values.items()}

    def _deserialize_map(self, values: Mapping[str, object]) -> dict[str, object]:
        return {
            key: self._deserializer.deserialize(value)
            for key, value in values.items()
        }

    @staticmethod
    def _account_from_item(value: Mapping[str, object]) -> PortfolioAccount:
        holdings = {
            asset_id: Holding(
                asset_id=asset_id,
                quantity=position["quantity"],
                remaining_cost_basis=position["remaining_cost_basis"],
                average_cost=position["average_cost"],
                currency=position["currency"],
            )
            for asset_id, position in value.get("holdings", {}).items()
        }
        return PortfolioAccount(
            portfolio_id=value["portfolio_id"],
            name=value["name"],
            currency=value["currency"],
            cash_balance=value["cash_balance"],
            holdings=holdings,
            version=int(value["version"]),
            owner_id=value.get("owner_id"),
        )


def _utc_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def _parse_utc(value: object) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
