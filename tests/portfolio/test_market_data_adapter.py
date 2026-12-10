from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.portfolio.exceptions import MarketPriceError, ValidationError
from backend.portfolio.market_data import InMemoryLatestPriceProvider
from backend.portfolio.models import Transaction
from backend.portfolio.repository import InMemoryTransactionRepository
from backend.portfolio.service import PortfolioService


UTC = timezone.utc
NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def service_with_holding() -> PortfolioService:
    service = PortfolioService(InMemoryTransactionRepository())
    service.create_transaction(
        Transaction(
            portfolio_id="portfolio-1",
            transaction_id="buy-1",
            asset_id="crypto:BTC",
            transaction_type="BUY",
            quantity=Decimal("1"),
            unit_price=Decimal("100"),
            fee=Decimal("0"),
            currency="USD",
            executed_at=NOW - timedelta(days=1),
            created_at=NOW - timedelta(days=1),
        )
    )
    return service


def provider(timestamp, currency="USD"):
    return InMemoryLatestPriceProvider(
        {"crypto:BTC": (Decimal("110"), currency, timestamp)}
    )


def test_fresh_tv2_protocol_quote_is_currency_checked_and_valued():
    valuation = service_with_holding().get_valuation_from_provider(
        "portfolio-1",
        provider(NOW - timedelta(minutes=1)),
        as_of=NOW,
        max_age_by_asset={"crypto:BTC": timedelta(minutes=5)},
    )

    assert valuation["currency"] == "USD"
    assert valuation["total_asset_market_value"] == Decimal("110")
    assert valuation["unrealized_pnl"] == Decimal("10")


def test_stale_future_and_non_utc_quotes_are_rejected():
    service = service_with_holding()
    max_age = {"crypto:BTC": timedelta(minutes=5)}

    with pytest.raises(MarketPriceError, match="stale"):
        service.get_valuation_from_provider(
            "portfolio-1",
            provider(NOW - timedelta(minutes=6)),
            as_of=NOW,
            max_age_by_asset=max_age,
        )
    with pytest.raises(MarketPriceError, match="future"):
        service.get_valuation_from_provider(
            "portfolio-1",
            provider(NOW + timedelta(seconds=1)),
            as_of=NOW,
            max_age_by_asset=max_age,
        )
    with pytest.raises(MarketPriceError, match="must use UTC"):
        service.get_valuation_from_provider(
            "portfolio-1",
            provider(
                datetime(
                    2026,
                    1,
                    1,
                    12,
                    0,
                    tzinfo=timezone(timedelta(hours=1)),
                )
            ),
            as_of=NOW,
            max_age_by_asset=max_age,
        )


def test_quote_requires_explicit_freshness_policy_and_propagates_currency_mismatch():
    service = service_with_holding()
    with pytest.raises(ValidationError, match="Missing freshness policy"):
        service.get_valuation_from_provider(
            "portfolio-1",
            provider(NOW),
            as_of=NOW,
            max_age_by_asset={},
        )
    with pytest.raises(MarketPriceError, match="Currency mismatch"):
        service.get_valuation_from_provider(
            "portfolio-1",
            provider(NOW, currency="USDT"),
            as_of=NOW,
            max_age_by_asset={"crypto:BTC": timedelta(minutes=1)},
        )


def test_missing_provider_price_is_not_replaced_with_zero():
    service = service_with_holding()
    with pytest.raises(MarketPriceError, match="Missing latest price"):
        service.get_valuation_from_provider(
            "portfolio-1",
            InMemoryLatestPriceProvider({}),
            as_of=NOW,
            max_age_by_asset={"crypto:BTC": timedelta(minutes=1)},
        )
