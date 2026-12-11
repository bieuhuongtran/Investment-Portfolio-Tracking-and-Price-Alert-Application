from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal


TransactionType = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class Transaction:
    portfolio_id: str
    transaction_id: str
    asset_id: str
    transaction_type: TransactionType
    quantity: Decimal
    unit_price: Decimal
    fee: Decimal
    currency: str
    executed_at: datetime
    created_at: datetime


@dataclass(frozen=True)
class Holding:
    asset_id: str
    quantity: Decimal
    remaining_cost_basis: Decimal
    average_cost: Decimal
    currency: str


@dataclass(frozen=True)
class PortfolioAccount:
    portfolio_id: str
    name: str
    currency: str
    cash_balance: Decimal
    holdings: dict[str, Holding]
    version: int
    owner_id: str | None = None


@dataclass(frozen=True)
class PortfolioSnapshot:
    portfolio_id: str
    timestamp: datetime
    holdings: tuple[Holding, ...]
    total_value: Decimal
    currency: str
