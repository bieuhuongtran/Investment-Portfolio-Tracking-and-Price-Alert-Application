from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from backend.portfolio.exceptions import MarketDataUnavailableError, MarketPriceError
from backend.portfolio.latest_prices import DynamoDBLatestPriceProvider


NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


class Table:
    def __init__(self, item):
        self.item = item
        self.requests = []

    def get_item(self, **kwargs):
        self.requests.append(kwargs)
        return {"Item": self.item} if self.item else {}


def item(**updates):
    return {
        "asset_id": "stock:AAPL", "symbol": "AAPL", "asset_type": "stock",
        "price": Decimal("120.00"), "currency": "USD",
        "timestamp": "2026-12-18T11:59:00Z",
        "fetched_at": "2026-12-18T11:59:10Z", "source": "fixture",
        **updates,
    }


def provider(table):
    return DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type={
            "stock": timedelta(minutes=5), "crypto": timedelta(seconds=60),
        },
        clock=lambda: NOW,
    )


def test_latest_prices_reads_exact_key_consistently_and_validates_full_contract():
    table = Table(item())
    quote = provider(table).get_record("stock:AAPL")
    assert quote.price == Decimal("120.00")
    assert quote.currency == "USD"
    assert table.requests == [{"Key": {"asset_id": "stock:AAPL"}, "ConsistentRead": True}]


def test_latest_prices_accepts_tv2_normalized_crypto_provider_symbol_alias():
    crypto_item = item(
        asset_id="crypto:BTC", symbol="BTCUSDT", asset_type="crypto",
    )
    table = Table(crypto_item)
    assert provider(table).get_record("crypto:BTC").symbol == "BTCUSDT"
    assert table.requests[0]["Key"] == {"asset_id": "crypto:BTC"}


@pytest.mark.parametrize("updates", [
    {"asset_id": "stock:MSFT"},
    {"symbol": "aapl"},
    {"price": 120.0},
    {"price": Decimal("NaN")},
    {"currency": "usD"},
    {"currency": "EUR"},
    {"symbol": "BTCUSDC", "asset_id": "stock:AAPL"},
    {"fetched_at": "2026-12-18T11:00:00Z"},
    {"timestamp": "2026-12-18T12:01:00Z"},
    {"timestamp": "2026-12-18T11:00:00+00:00"},
])
def test_latest_prices_rejects_invalid_identity_values_and_times(updates):
    with pytest.raises(MarketPriceError):
        provider(Table(item(**updates))).get_record("stock:AAPL")


def test_latest_prices_missing_quote_is_not_zero_and_invalid_asset_is_rejected():
    with pytest.raises(KeyError):
        provider(Table(None)).get_latest_price("stock:AAPL")
    with pytest.raises(MarketPriceError):
        provider(Table(item())).get_record("AAPL")


@pytest.mark.parametrize(
    "asset_id", ["crypto:BTC", "crypto:ETH", "stock:AAPL", "stock:TSLA"]
)
def test_latest_prices_accepts_each_tv2_contract_fixture_as_decimal(asset_id):
    fixture_path = Path(__file__).parents[1] / "fixtures" / "latest_prices.json"
    fixture_rows = json.loads(fixture_path.read_text(encoding="utf-8"))
    fixture = next(row for row in fixture_rows if row["asset_id"] == asset_id)
    fixture["price"] = Decimal(fixture["price"])
    table = Table(fixture)
    fixture_now = datetime(2026, 12, 8, 8, 10, tzinfo=timezone.utc)
    adapter = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type={
            "stock": timedelta(minutes=15), "crypto": timedelta(minutes=15),
        },
        clock=lambda: fixture_now,
    )

    quote = adapter.get_record(asset_id)

    assert isinstance(quote.price, Decimal)
    assert quote.asset_id == asset_id
    assert table.requests == [{"Key": {"asset_id": asset_id}, "ConsistentRead": True}]


def test_latest_prices_freshness_uses_fetched_at_not_market_timestamp():
    now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
    row = item(
        timestamp="2026-12-18T10:00:00Z",
        fetched_at="2026-12-18T11:59:00Z",
    )
    provider = DynamoDBLatestPriceProvider(
        Table(row),
        max_age_by_asset_type={"stock": timedelta(minutes=5), "crypto": timedelta(minutes=5)},
        clock=lambda: now,
    )

    assert provider.get_record("stock:AAPL").fetched_at == now - timedelta(minutes=1)


def test_latest_prices_rejects_stale_fetched_at_after_no_refresh():
    stale_time = NOW - timedelta(minutes=16)
    row = item(
        timestamp="2026-12-18T11:59:00Z",
        fetched_at=stale_time.isoformat().replace("+00:00", "Z"),
    )

    with pytest.raises(MarketPriceError, match="record is stale"):
        provider(Table(row)).get_record("stock:AAPL")


def test_latest_prices_rejects_invalid_fetched_at_and_does_not_use_zero():
    with pytest.raises(MarketPriceError, match="fetched_at must be UTC ISO-8601"):
        provider(Table(item(fetched_at="not-a-timestamp"))).get_record("stock:AAPL")
    with pytest.raises(KeyError):
        provider(Table(None)).get_record("stock:AAPL")


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        ("AccessDeniedException", "access_denied"),
        ("ResourceNotFoundException", "table_not_found"),
    ],
)
def test_latest_prices_maps_dynamodb_read_errors_without_exposing_service_details(code, reason):
    class FailingTable:
        def get_item(self, **kwargs):
            raise ClientError(
                {"Error": {"Code": code, "Message": "sensitive backend detail"}},
                "GetItem",
            )

    with pytest.raises(MarketDataUnavailableError) as error:
        provider(FailingTable()).get_record("stock:AAPL")

    assert error.value.reason == reason
    assert "sensitive backend detail" not in str(error.value)
