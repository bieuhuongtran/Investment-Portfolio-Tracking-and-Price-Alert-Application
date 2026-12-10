from datetime import datetime
from decimal import Decimal
from typing import Mapping, Protocol

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from .exceptions import DuplicateTransactionError
from .models import Transaction
from .transactions import validate_transaction


class TransactionRepository(Protocol):
    def add(self, transaction: Transaction) -> Transaction:
        ...

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]:
        ...


class DynamoDBTable(Protocol):
    def put_item(
        self,
        *,
        Item: Mapping[str, object],
        ConditionExpression: str,
    ) -> Mapping[str, object]:
        ...

    def query(
        self,
        *,
        KeyConditionExpression: object,
        ConsistentRead: bool,
        ExclusiveStartKey: Mapping[str, object] | None = None,
    ) -> Mapping[str, object]:
        ...


class InMemoryTransactionRepository:
    def __init__(self) -> None:
        self._transactions: dict[tuple[str, str], Transaction] = {}

    def add(self, transaction: Transaction) -> Transaction:
        key = (transaction.portfolio_id, transaction.transaction_id)
        if key in self._transactions:
            raise DuplicateTransactionError(
                f"Duplicate transaction_id: {transaction.transaction_id}"
            )
        self._transactions[key] = transaction
        return transaction

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]:
        result = list(self._transactions.values())
        if portfolio_id is not None:
            result = [
                item for item in result
                if item.portfolio_id == portfolio_id
            ]
        if asset_id is not None:
            result = [
                item for item in result
                if item.asset_id == asset_id
            ]
        return result


class DynamoDBTransactionRepository:
    def __init__(self, table: DynamoDBTable) -> None:
        self.table = table

    def add(self, transaction: Transaction) -> Transaction:
        validate_transaction(transaction)
        item = {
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
            self.table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(transaction_id)",
            )
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code == "ConditionalCheckFailedException":
                raise DuplicateTransactionError(
                    f"Duplicate transaction_id: {transaction.transaction_id}"
                ) from error
            raise
        return transaction

    def list(
        self,
        portfolio_id: str | None = None,
        asset_id: str | None = None,
    ) -> list[Transaction]:
        if portfolio_id is None:
            raise ValueError("portfolio_id is required for a DynamoDB query")

        result: list[Transaction] = []
        request: dict[str, object] = {
            "KeyConditionExpression": Key("portfolio_id").eq(portfolio_id),
            "ConsistentRead": True,
        }
        while True:
            response = self.table.query(**request)
            for item in response.get("Items", []):
                transaction = _transaction_from_item(item)
                if asset_id is None or transaction.asset_id == asset_id:
                    result.append(transaction)
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            request["ExclusiveStartKey"] = last_key
        return result


def _utc_timestamp(timestamp: datetime) -> str:
    return timestamp.isoformat().replace("+00:00", "Z")


def _transaction_from_item(item: Mapping[str, object]) -> Transaction:
    executed_at = datetime.fromisoformat(str(item["executed_at"]).replace("Z", "+00:00"))
    created_at = datetime.fromisoformat(str(item["created_at"]).replace("Z", "+00:00"))
    transaction = Transaction(
        portfolio_id=str(item["portfolio_id"]),
        transaction_id=str(item["transaction_id"]),
        asset_id=str(item["asset_id"]),
        transaction_type=item["transaction_type"],
        quantity=Decimal(item["quantity"]),
        unit_price=Decimal(item["unit_price"]),
        fee=Decimal(item["fee"]),
        currency=str(item["currency"]),
        executed_at=executed_at,
        created_at=created_at,
    )
    validate_transaction(transaction)
    return transaction
