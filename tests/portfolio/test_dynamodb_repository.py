from datetime import datetime, timezone
from decimal import Decimal

import pytest
from botocore.exceptions import ClientError

from backend.portfolio.exceptions import DuplicateTransactionError
from backend.portfolio.models import Transaction
from backend.portfolio.repository import DynamoDBTransactionRepository


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def transaction() -> Transaction:
    return Transaction(
        portfolio_id="portfolio-1",
        transaction_id="tx-1",
        asset_id="stock:ABC",
        transaction_type="BUY",
        quantity=Decimal("2"),
        unit_price=Decimal("100.25"),
        fee=Decimal("1.15"),
        currency="USD",
        executed_at=NOW,
        created_at=NOW,
    )


class FakeDynamoDBTable:
    def __init__(self, pages=None, put_error=None):
        self.pages = list(pages or [])
        self.put_error = put_error
        self.put_calls = []
        self.query_calls = []

    def put_item(self, *, Item, ConditionExpression):
        self.put_calls.append((Item, ConditionExpression))
        if self.put_error is not None:
            raise self.put_error
        return {}

    def query(
        self,
        *,
        KeyConditionExpression,
        ConsistentRead,
        ExclusiveStartKey=None,
    ):
        self.query_calls.append(
            (KeyConditionExpression, ConsistentRead, ExclusiveStartKey)
        )
        return self.pages.pop(0)


def test_dynamodb_add_preserves_decimal_values_and_conditions_for_duplicate():
    table = FakeDynamoDBTable()
    repository = DynamoDBTransactionRepository(table)

    assert repository.add(transaction()) == transaction()
    item, condition = table.put_calls[0]
    assert item["quantity"] == Decimal("2")
    assert item["unit_price"] == Decimal("100.25")
    assert item["executed_at"] == "2026-01-01T00:00:00Z"
    assert condition == "attribute_not_exists(transaction_id)"


def test_dynamodb_duplicate_condition_becomes_domain_duplicate_error():
    error = ClientError(
        {"Error": {"Code": "ConditionalCheckFailedException"}},
        "PutItem",
    )
    repository = DynamoDBTransactionRepository(FakeDynamoDBTable(put_error=error))

    with pytest.raises(DuplicateTransactionError):
        repository.add(transaction())


def test_dynamodb_query_paginates_and_round_trips_transactions():
    first = {
        "portfolio_id": "portfolio-1",
        "transaction_id": "tx-1",
        "asset_id": "stock:ABC",
        "transaction_type": "BUY",
        "quantity": Decimal("2"),
        "unit_price": Decimal("100.25"),
        "fee": Decimal("1.15"),
        "currency": "USD",
        "executed_at": "2026-01-01T00:00:00Z",
        "created_at": "2026-01-01T00:00:00Z",
    }
    second = {**first, "transaction_id": "tx-2", "asset_id": "crypto:BTC"}
    cursor = {"portfolio_id": "portfolio-1", "transaction_id": "cursor"}
    table = FakeDynamoDBTable(
        pages=[
            {"Items": [first], "LastEvaluatedKey": cursor},
            {"Items": [second]},
        ]
    )
    repository = DynamoDBTransactionRepository(table)

    result = repository.list("portfolio-1")

    assert [item.transaction_id for item in result] == ["tx-1", "tx-2"]
    assert result[0].unit_price == Decimal("100.25")
    assert result[0].executed_at == NOW
    assert table.query_calls[0][1] is True
    assert table.query_calls[0][2] is None
    assert table.query_calls[1][2] == cursor


def test_dynamodb_query_requires_partition_key_and_propagates_other_errors():
    repository = DynamoDBTransactionRepository(FakeDynamoDBTable())
    with pytest.raises(ValueError, match="portfolio_id"):
        repository.list()

    failure = ClientError(
        {"Error": {"Code": "ProvisionedThroughputExceededException"}},
        "Query",
    )
    table = FakeDynamoDBTable()
    table.query = lambda **kwargs: (_ for _ in ()).throw(failure)
    with pytest.raises(ClientError):
        DynamoDBTransactionRepository(table).list("portfolio-1")
