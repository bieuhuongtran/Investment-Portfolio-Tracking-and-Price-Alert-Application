"""Immutable, locally testable portfolio snapshots and snapshot history."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from threading import RLock
from typing import Protocol

from boto3.dynamodb.conditions import Key
import pandas as pd

from .exceptions import ValidationError
from .models import Holding, PortfolioSnapshot
from .performance import (
    annualized_return,
    annualized_volatility,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
)
from .transactions import validate_currency_code
from .valuation import value_portfolio


class SnapshotRepository(Protocol):
    def add(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot: ...

    def list(self, portfolio_id: str) -> list[PortfolioSnapshot]: ...


def create_portfolio_snapshot(
    portfolio_id: str,
    holdings: dict[str, Holding],
    latest_prices: dict[str, object],
    *,
    timestamp: datetime,
    currencies: dict[str, str] | None = None,
    portfolio_currency: str = "USD",
) -> PortfolioSnapshot:
    if not isinstance(portfolio_id, str) or not portfolio_id.strip():
        raise ValidationError("portfolio_id is required")
    if not isinstance(timestamp, datetime) or timestamp.utcoffset() is None:
        raise ValidationError("snapshot timestamp must be timezone-aware")
    if timestamp.utcoffset().total_seconds() != 0:
        raise ValidationError("snapshot timestamp must use UTC")
    validate_currency_code(portfolio_currency)
    valuation = value_portfolio(
        holdings,
        latest_prices,
        currencies,
        portfolio_currency,
    )
    total_value = valuation["total_asset_market_value"]
    if total_value <= 0:
        raise ValidationError("portfolio snapshot value must be positive")
    ordered_holdings = tuple(holdings[key] for key in sorted(holdings))
    return PortfolioSnapshot(
        portfolio_id=portfolio_id,
        timestamp=timestamp,
        holdings=ordered_holdings,
        total_value=total_value,
        currency=portfolio_currency,
    )


class InMemorySnapshotRepository:
    def __init__(self) -> None:
        self._snapshots: dict[str, dict[datetime, PortfolioSnapshot]] = {}
        self._lock = RLock()

    def add(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot:
        _validate_snapshot(snapshot)
        with self._lock:
            rows = self._snapshots.setdefault(snapshot.portfolio_id, {})
            if snapshot.timestamp in rows:
                raise ValueError("snapshot timestamp already exists")
            rows[snapshot.timestamp] = snapshot
            return snapshot

    def list(self, portfolio_id: str) -> list[PortfolioSnapshot]:
        with self._lock:
            rows = self._snapshots.get(portfolio_id, {})
            return [rows[key] for key in sorted(rows)]


class DynamoDBSnapshotRepository:
    """Snapshot storage for PortfolioSnapshots(portfolio_id, timestamp)."""

    def __init__(self, table: object) -> None:
        self.table = table

    def add(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot:
        _validate_snapshot(snapshot)
        item = {
            "portfolio_id": snapshot.portfolio_id,
            "timestamp": _timestamp_text(snapshot.timestamp),
            "holdings": [
                {
                    "asset_id": holding.asset_id,
                    "quantity": holding.quantity,
                    "remaining_cost_basis": holding.remaining_cost_basis,
                    "average_cost": holding.average_cost,
                    "currency": holding.currency,
                }
                for holding in snapshot.holdings
            ],
            "total_value": snapshot.total_value,
            "currency": snapshot.currency,
        }
        self.table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(#timestamp)",
            ExpressionAttributeNames={"#timestamp": "timestamp"},
        )
        return snapshot

    def list(self, portfolio_id: str) -> list[PortfolioSnapshot]:
        rows: list[PortfolioSnapshot] = []
        request: dict[str, object] = {
            "KeyConditionExpression": Key("portfolio_id").eq(portfolio_id),
            "ConsistentRead": True,
            "ScanIndexForward": True,
        }
        while True:
            response = self.table.query(**request)
            rows.extend(_snapshot_from_item(item) for item in response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                return rows
            request["ExclusiveStartKey"] = last_key


def snapshot_performance(
    snapshots: list[PortfolioSnapshot],
    *,
    periods_per_year: int = 252,
    risk_free_rate: float = 0.0,
) -> dict[str, object]:
    ordered = sorted(snapshots, key=lambda item: item.timestamp)
    for snapshot in ordered:
        _validate_snapshot(snapshot)
    if len(ordered) < 3:
        return {"observations": len(ordered), "metrics": None}
    if len({item.timestamp for item in ordered}) != len(ordered):
        raise ValidationError("snapshot timestamps must be unique")
    if len({item.currency for item in ordered}) != 1:
        raise ValidationError("snapshot history must use one currency")
    values = [item.total_value for item in ordered]
    if any(value <= 0 for value in values):
        raise ValidationError("snapshot values must be positive to calculate returns")
    prices = pd.Series(
        [float(value) for value in values],
        index=pd.DatetimeIndex([item.timestamp for item in ordered]),
    )
    returns = simple_returns(prices)
    return {
        "observations": len(ordered),
        "currency": ordered[-1].currency,
        "metrics": {
            "total_return": float(values[-1] / values[0] - Decimal("1")),
            "annualized_return": annualized_return(returns, periods_per_year),
            "annualized_volatility": annualized_volatility(
                returns,
                periods_per_year,
            ),
            "sharpe_ratio": sharpe_ratio(
                returns,
                periods_per_year,
                annual_risk_free_rate=risk_free_rate,
            ),
            "maximum_drawdown": maximum_drawdown(returns),
        },
    }


def _timestamp_text(timestamp: datetime) -> str:
    return (
        timestamp.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _validate_snapshot(snapshot: PortfolioSnapshot) -> None:
    if not isinstance(snapshot.portfolio_id, str) or not snapshot.portfolio_id.strip():
        raise ValidationError("snapshot portfolio_id is required")
    if not isinstance(snapshot.timestamp, datetime) or snapshot.timestamp.utcoffset() is None:
        raise ValidationError("snapshot timestamp must be timezone-aware")
    if snapshot.timestamp.utcoffset().total_seconds() != 0:
        raise ValidationError("snapshot timestamp must use UTC")
    if not isinstance(snapshot.total_value, Decimal) or not snapshot.total_value.is_finite():
        raise ValidationError("snapshot total_value must be a finite Decimal")
    if snapshot.total_value <= 0:
        raise ValidationError("snapshot total_value must be positive")
    validate_currency_code(snapshot.currency)
    asset_ids = [holding.asset_id for holding in snapshot.holdings]
    if len(asset_ids) != len(set(asset_ids)):
        raise ValidationError("snapshot holdings must have unique asset IDs")
    if any(holding.currency != snapshot.currency for holding in snapshot.holdings):
        raise ValidationError("snapshot holdings must use the snapshot currency")


def _snapshot_from_item(item: dict[str, object]) -> PortfolioSnapshot:
    timestamp = datetime.fromisoformat(
        str(item["timestamp"]).replace("Z", "+00:00")
    )
    holdings = tuple(
        Holding(
            asset_id=str(row["asset_id"]),
            quantity=Decimal(row["quantity"]),
            remaining_cost_basis=Decimal(row["remaining_cost_basis"]),
            average_cost=Decimal(row["average_cost"]),
            currency=str(row["currency"]),
        )
        for row in item.get("holdings", [])
    )
    return PortfolioSnapshot(
        portfolio_id=str(item["portfolio_id"]),
        timestamp=timestamp,
        holdings=holdings,
        total_value=Decimal(item["total_value"]),
        currency=str(item["currency"]),
    )
