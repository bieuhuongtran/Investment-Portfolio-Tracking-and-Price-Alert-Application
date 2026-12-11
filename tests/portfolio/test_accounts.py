from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from threading import Barrier

import pytest
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from backend.portfolio.accounts import (
    DynamoDBPortfolioAccountRepository,
    InMemoryPortfolioAccountRepository,
)
from backend.portfolio.exceptions import (
    ConcurrentPortfolioUpdate,
    DuplicateTransactionError,
    InsufficientCashError,
    InsufficientHoldingError,
    ValidationError,
)
from backend.portfolio.models import Transaction
from backend.portfolio.service import PortfolioService


UTC = timezone.utc
NOW = datetime(2026, 12, 11, tzinfo=UTC)


def trade(tx_id: str, side: str, qty: str, price: str) -> Transaction:
    return Transaction(
        portfolio_id="p1",
        transaction_id=tx_id,
        asset_id="stock:AAPL",
        transaction_type=side,
        quantity=Decimal(qty),
        unit_price=Decimal(price),
        fee=Decimal("0"),
        currency="USD",
        executed_at=NOW,
        created_at=NOW,
    )


def test_portfolio_crud_and_ledger_cash_cost_basis_are_consistent():
    repository = InMemoryPortfolioAccountRepository()
    service = PortfolioService(repository)
    created = service.create_portfolio("p1", "Retirement", initial_cash=Decimal("500"))
    assert created.version == 0
    service.create_transaction(trade("buy-1", "BUY", "10", "20"))
    service.create_transaction(trade("sell-1", "SELL", "2", "25"))

    portfolio = service.get_portfolio("p1")
    assert portfolio.cash_balance == Decimal("350")
    assert portfolio.version == 2
    assert portfolio.holdings["stock:AAPL"].quantity == Decimal("8")
    assert portfolio.holdings["stock:AAPL"].average_cost == Decimal("20")
    assert len(service.get_transactions("p1")) == 2
    assert service.rename_portfolio("p1", "Long term").name == "Long term"
    assert [row.portfolio_id for row in service.list_portfolios()] == ["p1"]
    with pytest.raises(ValueError, match="transaction history"):
        service.delete_portfolio("p1")


def test_in_memory_portfolio_trades_prevent_oversell_and_insufficient_cash():
    service = PortfolioService(InMemoryPortfolioAccountRepository())
    service.create_portfolio("p1", "Test", initial_cash=Decimal("50"))
    with pytest.raises(InsufficientCashError, match="insufficient portfolio cash"):
        service.create_transaction(trade("too-large", "BUY", "3", "20"))
    service.create_transaction(trade("buy", "BUY", "2", "20"))
    with pytest.raises(InsufficientHoldingError, match="exceeds holding"):
        service.create_transaction(trade("oversell", "SELL", "3", "20"))
    assert service.get_portfolio("p1").holdings["stock:AAPL"].quantity == Decimal("2")
    assert service.get_portfolio("p1").cash_balance == Decimal("10")


def test_concurrent_in_memory_sells_are_serialized_by_portfolio_lock():
    service = PortfolioService(InMemoryPortfolioAccountRepository())
    service.create_portfolio("p1", "Test", initial_cash=Decimal("100"))
    service.create_transaction(trade("buy", "BUY", "10", "10"))
    barrier = Barrier(8)

    def sell(index: int) -> bool:
        barrier.wait()
        try:
            service.create_transaction(trade(f"sell-{index}", "SELL", "2", "11"))
            return True
        except (InsufficientHoldingError, ValidationError):
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(sell, range(8)))
    assert sum(outcomes) == 5
    portfolio = service.get_portfolio("p1")
    assert portfolio.holdings == {}
    assert portfolio.cash_balance == Decimal("110")
    assert portfolio.version == 6


class FakeLowLevelClient:
    def __init__(self, *, transaction_item=None, transact_error=None):
        serializer = TypeSerializer()
        self.portfolio_item = {
            key: serializer.serialize(value)
            for key, value in {
                "portfolio_id": "p1",
                "name": "Test",
                "currency": "USD",
                "cash_balance": Decimal("100"),
                "holdings": {},
                "version": 4,
            }.items()
        }
        self.transaction_item = transaction_item
        self.transact_error = transact_error
        self.transact_request = None
        self.delete_request = None

    def put_item(self, *, TableName, Item, ConditionExpression):
        self.portfolio_item = Item
        self.put_condition = ConditionExpression

    def get_item(self, *, TableName, Key, ConsistentRead):
        if TableName == "Portfolios":
            return {"Item": self.portfolio_item}
        return {"Item": self.transaction_item} if self.transaction_item else {}

    def query(self, **kwargs):
        return {"Items": []}

    def transact_write_items(self, *, TransactItems):
        self.transact_request = TransactItems
        if self.transact_error:
            raise self.transact_error

    def scan(self, *, TableName, ConsistentRead, **kwargs):
        return {"Items": [self.portfolio_item]}

    def update_item(self, *, TableName, Key, ExpressionAttributeValues, **kwargs):
        self.portfolio_item["name"] = {"S": ExpressionAttributeValues[":name"]["S"]}

    def delete_item(self, **kwargs):
        self.delete_request = kwargs


def test_dynamodb_portfolio_crud_uses_contract_key_and_safe_delete_condition():
    client = FakeLowLevelClient()
    repository = DynamoDBPortfolioAccountRepository(client)
    created = repository.create_portfolio(
        "new", "New account", initial_cash=Decimal("250")
    )
    assert created.cash_balance == Decimal("250")
    assert client.put_condition == "attribute_not_exists(portfolio_id)"
    assert repository.rename_portfolio("new", "Renamed").name == "Renamed"
    assert [account.portfolio_id for account in repository.list_portfolios()] == ["new"]
    repository.delete_portfolio("new")
    assert "#version = :zero" in client.delete_request["ConditionExpression"]
    assert "size(#holdings) = :zero" in client.delete_request["ConditionExpression"]


def test_dynamodb_trade_uses_atomic_ledger_put_and_portfolio_version_guard():
    client = FakeLowLevelClient()
    repository = DynamoDBPortfolioAccountRepository(client)
    repository.apply_transaction(trade("tx-atomic", "BUY", "2", "10"))

    update, put = client.transact_request
    assert update["Update"]["ConditionExpression"] == (
        "attribute_exists(portfolio_id) AND #version = :expected_version"
    )
    assert update["Update"]["ExpressionAttributeValues"][":expected_version"] == {
        "N": "4"
    }
    assert update["Update"]["ExpressionAttributeValues"][":next_version"] == {
        "N": "5"
    }
    assert put["Put"]["ConditionExpression"] == "attribute_not_exists(transaction_id)"
    assert put["Put"]["Item"]["transaction_id"] == {"S": "tx-atomic"}


def test_dynamodb_transaction_cancellation_distinguishes_duplicate_and_version_conflict():
    error = ClientError(
        {
            "Error": {"Code": "TransactionCanceledException", "Message": "cancelled"},
            "ResponseMetadata": {"HTTPStatusCode": 400},
        },
        "TransactWriteItems",
    )
    serializer = TypeSerializer()
    existing = {
        key: serializer.serialize(value)
        for key, value in {
            "portfolio_id": "p1",
            "transaction_id": "tx-duplicate",
        }.items()
    }
    duplicate_repo = DynamoDBPortfolioAccountRepository(
        FakeLowLevelClient(transaction_item=existing, transact_error=error)
    )
    with pytest.raises(DuplicateTransactionError):
        duplicate_repo.apply_transaction(trade("tx-duplicate", "BUY", "1", "10"))

    stale_repo = DynamoDBPortfolioAccountRepository(
        FakeLowLevelClient(transact_error=error)
    )
    with pytest.raises(ConcurrentPortfolioUpdate, match="retry"):
        stale_repo.apply_transaction(trade("tx-stale", "BUY", "1", "10"))
