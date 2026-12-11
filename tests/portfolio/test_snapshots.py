from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.portfolio.exceptions import MarketPriceError, ValidationError
from backend.portfolio.models import Holding, PortfolioSnapshot, Transaction
from backend.portfolio.repository import InMemoryTransactionRepository
from backend.portfolio.service import PortfolioService
from backend.portfolio.snapshots import (
    DynamoDBSnapshotRepository,
    InMemorySnapshotRepository,
    create_portfolio_snapshot,
)


UTC = timezone.utc
T0 = datetime(2026, 12, 1, tzinfo=UTC)


def make_snapshot(timestamp: datetime, value: str) -> PortfolioSnapshot:
    holding = Holding("stock:AAPL", Decimal("1"), Decimal("100"), Decimal("100"), "USD")
    return PortfolioSnapshot("p1", timestamp, (holding,), Decimal(value), "USD")


def test_service_snapshots_capture_holdings_value_and_performance():
    service = PortfolioService(InMemoryTransactionRepository())
    service.create_transaction(
        Transaction(
            "p1",
            "buy",
            "stock:AAPL",
            "BUY",
            Decimal("2"),
            Decimal("50"),
            Decimal("0"),
            "USD",
            T0,
            T0,
        )
    )
    first = service.create_snapshot(
        "p1", {"stock:AAPL": Decimal("55")}, timestamp=T0 + timedelta(days=1)
    )
    second = service.create_snapshot(
        "p1", {"stock:AAPL": Decimal("50")}, timestamp=T0 + timedelta(days=2)
    )
    third = service.create_snapshot(
        "p1", {"stock:AAPL": Decimal("60")}, timestamp=T0 + timedelta(days=3)
    )

    assert first.holdings[0].quantity == Decimal("2")
    assert first.total_value == Decimal("110")
    assert [row.timestamp for row in service.get_snapshots("p1")] == [
        first.timestamp,
        second.timestamp,
        third.timestamp,
    ]
    metrics = service.get_snapshot_performance("p1")
    assert metrics["metrics"]["total_return"] == pytest.approx(60 / 55 - 1)
    assert metrics["observations"] == 3


def test_snapshot_requires_complete_prices_and_utc_timestamp():
    holding = Holding("stock:AAPL", Decimal("1"), Decimal("10"), Decimal("10"), "USD")
    with pytest.raises(MarketPriceError, match="Missing latest price"):
        create_portfolio_snapshot("p1", {holding.asset_id: holding}, {}, timestamp=T0)
    with pytest.raises(ValidationError, match="use UTC"):
        create_portfolio_snapshot(
            "p1",
            {holding.asset_id: holding},
            {holding.asset_id: Decimal("11")},
            timestamp=T0.astimezone(timezone(timedelta(hours=7))),
        )


def test_snapshot_history_rejects_duplicate_timestamp_and_short_series_has_no_metrics():
    repository = InMemorySnapshotRepository()
    snapshot = make_snapshot(T0, "100")
    repository.add(snapshot)
    with pytest.raises(ValueError, match="already exists"):
        repository.add(snapshot)
    service = PortfolioService(InMemoryTransactionRepository(), repository)
    assert service.get_snapshot_performance("p1")["metrics"] is None


class FakeSnapshotTable:
    def __init__(self):
        self.items = []
        self.put_call = None
        self.page = 0

    def put_item(self, **kwargs):
        self.put_call = kwargs

    def query(self, **kwargs):
        self.page += 1
        if self.page == 1:
            return {"Items": [self.items[0]], "LastEvaluatedKey": {"timestamp": "next"}}
        return {"Items": self.items[1:]}


def test_dynamodb_snapshot_round_trip_and_paginated_consistent_query():
    table = FakeSnapshotTable()
    repository = DynamoDBSnapshotRepository(table)
    one = make_snapshot(T0, "100")
    two = make_snapshot(T0 + timedelta(days=1), "110")
    repository.add(one)
    assert table.put_call["ConditionExpression"] == "attribute_not_exists(#timestamp)"
    table.items = [
        {
            "portfolio_id": row.portfolio_id,
            "timestamp": row.timestamp.isoformat().replace("+00:00", "Z"),
            "holdings": [
                {
                    "asset_id": h.asset_id,
                    "quantity": h.quantity,
                    "remaining_cost_basis": h.remaining_cost_basis,
                    "average_cost": h.average_cost,
                    "currency": h.currency,
                }
                for h in row.holdings
            ],
            "total_value": row.total_value,
            "currency": row.currency,
        }
        for row in (one, two)
    ]

    rows = repository.list("p1")
    assert [row.total_value for row in rows] == [Decimal("100"), Decimal("110")]
    assert table.page == 2
