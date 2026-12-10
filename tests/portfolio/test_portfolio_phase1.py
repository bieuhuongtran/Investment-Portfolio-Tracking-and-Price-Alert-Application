from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.portfolio.exceptions import (
    DuplicateTransactionError,
    InsufficientHoldingError,
    MarketPriceError,
    ValidationError,
)
from backend.portfolio.holdings import calculate_holdings
from backend.portfolio.models import Transaction
from backend.portfolio.pnl import realized_pnl_by_transaction, unrealized_pnl
from backend.portfolio.repository import InMemoryTransactionRepository
from backend.portfolio.service import PortfolioService
from backend.portfolio.valuation import value_portfolio


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def transaction(
    transaction_id: str,
    transaction_type: str,
    quantity: str,
    unit_price: str,
    fee: str = "0",
    seconds: int = 0,
    currency: str = "USD",
) -> Transaction:
    return Transaction(
        portfolio_id="portfolio-1",
        transaction_id=transaction_id,
        asset_id="crypto:BTC",
        transaction_type=transaction_type,
        quantity=Decimal(quantity),
        unit_price=Decimal(unit_price),
        fee=Decimal(fee),
        currency=currency,
        executed_at=START + timedelta(seconds=seconds),
        created_at=START + timedelta(seconds=seconds),
    )


def smoke_transactions() -> list[Transaction]:
    return [
        transaction("buy-1", "BUY", "2", "100", "2"),
        transaction("buy-2", "BUY", "1", "130", "1", 1),
        transaction("sell-1", "SELL", "1", "150", "1", 2),
    ]


def test_smoke_weighted_average_and_pnl():
    transactions = smoke_transactions()
    holdings = calculate_holdings(transactions)
    holding = holdings["crypto:BTC"]

    assert holding.quantity == Decimal("2")
    assert holding.remaining_cost_basis == Decimal("222")
    assert holding.average_cost == Decimal("111")

    realized = realized_pnl_by_transaction(transactions)
    assert realized["sell-1"] == Decimal("38")

    unrealized, unrealized_pct = unrealized_pnl(
        holding,
        Decimal("160"),
    )
    valuation = value_portfolio(
        holdings,
        {"crypto:BTC": Decimal("160")},
        {"crypto:BTC": "USD"},
    )

    assert valuation["total_asset_market_value"] == Decimal("320")
    assert unrealized == Decimal("98")
    assert unrealized_pct == (
        Decimal("98") / Decimal("222") * Decimal("100")
    )
    assert valuation["asset_weights"]["crypto:BTC"] == Decimal("1")


def test_unrealized_percentage_is_calculated_against_cost_basis():
    holding = calculate_holdings(smoke_transactions())["crypto:BTC"]
    _, percentage = unrealized_pnl(holding, Decimal("160"))
    assert percentage == (Decimal("98") / Decimal("222") * Decimal("100"))


def test_partial_sale_does_not_change_remaining_average_for_full_liquidation():
    holdings = calculate_holdings(smoke_transactions())
    assert holdings["crypto:BTC"].remaining_cost_basis == Decimal("222")

    full_sale = smoke_transactions() + [
        transaction("sell-2", "SELL", "2", "160", "0", 3)
    ]
    result = calculate_holdings(full_sale)["crypto:BTC"]
    assert result.quantity == Decimal("0")
    assert result.remaining_cost_basis == Decimal("0")
    assert result.average_cost == Decimal("0")


def test_duplicate_transaction_id_is_rejected():
    repository = InMemoryTransactionRepository()
    service = PortfolioService(repository)
    service.create_transaction(transaction("same-id", "BUY", "1", "100"))
    with pytest.raises(DuplicateTransactionError):
        service.create_transaction(transaction("same-id", "BUY", "1", "100"))


def test_sell_cannot_exceed_holding():
    service = PortfolioService(InMemoryTransactionRepository())
    with pytest.raises(InsufficientHoldingError):
        service.create_transaction(
            transaction("oversell", "SELL", "1", "100")
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("quantity", "0"),
        ("unit_price", "-1"),
        ("fee", "-0.01"),
    ],
)
def test_invalid_transaction_values(field, value):
    values = {
        "quantity": "1",
        "unit_price": "100",
        "fee": "0",
    }
    values[field] = value
    item = transaction(
        "invalid",
        "BUY",
        values["quantity"],
        values["unit_price"],
        values["fee"],
    )
    repository = InMemoryTransactionRepository()
    with pytest.raises(ValidationError):
        PortfolioService(repository).create_transaction(item)


def test_float_transaction_value_is_rejected():
    item = transaction("float-buy", "BUY", "1", "100")
    item = Transaction(
        **{**item.__dict__, "quantity": 1.5}
    )
    with pytest.raises(ValidationError):
        PortfolioService(InMemoryTransactionRepository()).create_transaction(item)


def test_mixed_currency_for_same_asset_is_rejected_without_storing_transaction():
    repository = InMemoryTransactionRepository()
    service = PortfolioService(repository)
    service.create_transaction(transaction("usd-buy", "BUY", "1", "100"))

    with pytest.raises(ValidationError, match="Currency mismatch"):
        service.create_transaction(
            transaction("eur-buy", "BUY", "1", "100", currency="EUR", seconds=1)
        )

    assert [item.transaction_id for item in repository.list("portfolio-1")] == [
        "usd-buy"
    ]


def test_mixed_currency_history_is_rejected_by_financial_calculators():
    transactions = [
        transaction("usd-buy", "BUY", "1", "100"),
        transaction("eur-buy", "BUY", "1", "100", seconds=1, currency="EUR"),
    ]

    with pytest.raises(ValidationError, match="Currency mismatch"):
        calculate_holdings(transactions)
    with pytest.raises(ValidationError, match="Currency mismatch"):
        realized_pnl_by_transaction(transactions)


@pytest.mark.parametrize("currency", ["US$", "USD1", "usD"])
def test_currency_must_be_an_uppercase_ascii_code(currency):
    with pytest.raises(ValidationError, match="currency"):
        PortfolioService(InMemoryTransactionRepository()).create_transaction(
            transaction("invalid-currency", "BUY", "1", "100", currency=currency)
        )


def test_financial_calculators_reject_mixed_portfolio_histories():
    first = transaction("buy-1", "BUY", "1", "100")
    second = replace(first, portfolio_id="portfolio-2", transaction_id="buy-2")

    with pytest.raises(ValidationError, match="one portfolio"):
        calculate_holdings([first, second])


def test_financial_calculators_reject_duplicate_transaction_ids():
    buy = transaction("same-id", "BUY", "1", "100")
    duplicate = replace(buy, unit_price=Decimal("101"))

    with pytest.raises(DuplicateTransactionError):
        calculate_holdings([buy, duplicate])


def test_repeating_average_cost_uses_decimal_context_precision():
    transactions = [
        transaction("buy-1", "BUY", "1", "1"),
        transaction("buy-2", "BUY", "1", "2", seconds=1),
        transaction("buy-3", "BUY", "1", "2", seconds=2),
    ]

    holding = calculate_holdings(transactions)["crypto:BTC"]
    assert holding.average_cost == Decimal(
        "1.666666666666666666666666667"
    )
    assert holding.remaining_cost_basis == Decimal("5")


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        datetime(2026, 1, 1),
        datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=1))),
    ],
)
def test_invalid_transaction_timestamps_raise_validation_error(timestamp):
    item = transaction("invalid-time", "BUY", "1", "100")
    with pytest.raises(ValidationError):
        PortfolioService(InMemoryTransactionRepository()).create_transaction(
            replace(item, executed_at=timestamp)
        )


def test_same_timestamp_transactions_use_created_at_order():
    buy = transaction("a-buy", "BUY", "1", "100")
    sell = Transaction(
        portfolio_id="portfolio-1",
        transaction_id="b-sell",
        asset_id="crypto:BTC",
        transaction_type="SELL",
        quantity=Decimal("1"),
        unit_price=Decimal("150"),
        fee=Decimal("0"),
        currency="USD",
        executed_at=START,
        created_at=START + timedelta(seconds=1),
    )
    holding = calculate_holdings([sell, buy])["crypto:BTC"]
    assert holding.quantity == Decimal("0")


def test_missing_and_currency_mismatched_prices_are_rejected():
    holding = calculate_holdings(smoke_transactions())
    with pytest.raises(MarketPriceError):
        value_portfolio(holding, {})
    with pytest.raises(MarketPriceError):
        value_portfolio(
            holding,
            {"crypto:BTC": Decimal("160")},
            {"crypto:BTC": "USDT"},
        )


def test_non_usd_holding_is_not_valued_as_usd_without_fx():
    service = PortfolioService(InMemoryTransactionRepository())
    service.create_transaction(
        transaction("eur-buy", "BUY", "1", "100", currency="EUR")
    )

    with pytest.raises(MarketPriceError, match="currency conversion is unavailable"):
        service.get_valuation(
            "portfolio-1",
            {"crypto:BTC": Decimal("110")},
        )


def test_valuation_succeeds_when_holding_quote_and_portfolio_currencies_match():
    service = PortfolioService(InMemoryTransactionRepository())
    service.create_transaction(
        transaction("eur-buy", "BUY", "1", "100", currency="EUR")
    )

    valuation = service.get_valuation(
        "portfolio-1",
        {"crypto:BTC": Decimal("110")},
        {"crypto:BTC": "EUR"},
        portfolio_currency="EUR",
    )

    assert valuation["currency"] == "EUR"
    assert valuation["total_asset_market_value"] == Decimal("110")
    assert valuation["remaining_cost_basis"] == Decimal("100")
    assert valuation["unrealized_pnl"] == Decimal("10")


def test_empty_currency_map_does_not_assume_default_currency():
    holdings = calculate_holdings(
        [transaction("eur-buy", "BUY", "1", "100", currency="EUR")]
    )

    with pytest.raises(MarketPriceError, match="Missing price currency"):
        value_portfolio(
            holdings,
            {"crypto:BTC": Decimal("110")},
            {},
        )


@pytest.mark.parametrize("invalid_price", [Decimal("NaN"), Decimal("Infinity"), Decimal("-1"), 160.5, True])
def test_invalid_market_prices_are_rejected(invalid_price):
    holding = calculate_holdings(smoke_transactions())["crypto:BTC"]
    with pytest.raises(ValidationError):
        unrealized_pnl(holding, invalid_price)


def test_realized_pnl_rejects_oversell_directly():
    oversell = [
        transaction("buy-1", "BUY", "1", "100"),
        transaction("sell-1", "SELL", "2", "150"),
    ]
    with pytest.raises(InsufficientHoldingError):
        realized_pnl_by_transaction(oversell)


def test_zero_cost_basis_has_unrealized_percentage_zero():
    holding = calculate_holdings([
        transaction("buy-1", "BUY", "1", "100"),
        transaction("sell-1", "SELL", "1", "100"),
    ])["crypto:BTC"]
    pnl, percentage = unrealized_pnl(holding, Decimal("160"))
    assert pnl == Decimal("0")
    assert percentage == Decimal("0")
