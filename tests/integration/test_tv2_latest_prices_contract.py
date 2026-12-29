"""Mock-backed TV2 LatestPrices to Portfolio API and snapshot integration.

These contract integration tests use the published TV2 item schema. They do
not connect to AWS; the live, read-only smoke command is separate.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

import pytest
from botocore.exceptions import ClientError, NoCredentialsError

from backend.portfolio.accounts import InMemoryPortfolioAccountRepository
from backend.portfolio.api import handler
from backend.portfolio.latest_prices import DynamoDBLatestPriceProvider
from backend.portfolio.models import Transaction
from backend.portfolio.service import PortfolioService
from backend.portfolio.snapshots import InMemorySnapshotRepository
from scripts.smoke_test_latest_prices import run_smoke
from backend.storage.latest_prices_repo import LatestPricesRepository


AS_OF = datetime(2026, 12, 8, 8, 10, tzinfo=timezone.utc)
ASSETS = ("crypto:BTC", "crypto:ETH", "stock:AAPL", "stock:TSLA")
FRESHNESS = {"stock": timedelta(minutes=15), "crypto": timedelta(minutes=15)}


def fixture_items():
    path = Path(__file__).parents[1] / "fixtures" / "latest_prices.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    return {
        row["asset_id"]: {**row, "price": Decimal(row["price"])}
        for row in rows
    }


class FixtureLatestPricesTable:
    def __init__(self, items=None, error_code=None):
        self.items = items or {}
        self.error_code = error_code
        self.requests = []

    def get_item(self, **request):
        self.requests.append(request)
        if self.error_code:
            raise ClientError(
                {"Error": {"Code": self.error_code, "Message": "private AWS response"}},
                "GetItem",
            )
        asset_id = request["Key"]["asset_id"]
        item = self.items.get(asset_id)
        return {"Item": item} if item else {}


def portfolio_service_with_four_assets():
    service = PortfolioService(InMemoryPortfolioAccountRepository())
    service.create_portfolio(
        "p-tv2", "TV2 fixture portfolio", owner_id="alice",
        initial_cash=Decimal("20000"),
    )
    transactions = (
        ("01-buy-aapl", "stock:AAPL", "BUY", "10", "100"),
        ("02-sell-aapl", "stock:AAPL", "SELL", "2", "120"),
        ("03-buy-tsla", "stock:TSLA", "BUY", "2", "200"),
        ("04-buy-btc", "crypto:BTC", "BUY", "0.1", "90000"),
        ("05-buy-eth", "crypto:ETH", "BUY", "1", "3000"),
    )
    executed_at = AS_OF - timedelta(days=1)
    for transaction_id, asset_id, side, quantity, unit_price in transactions:
        service.create_transaction(Transaction(
            portfolio_id="p-tv2",
            transaction_id=transaction_id,
            asset_id=asset_id,
            transaction_type=side,
            quantity=Decimal(quantity),
            unit_price=Decimal(unit_price),
            fee=Decimal("0"),
            currency="USD",
            executed_at=executed_at,
            created_at=executed_at,
        ))
    return service


def test_tv2_fixture_flows_through_dashboard_valuation_and_snapshot(monkeypatch):
    import backend.portfolio.lambda_handlers as lambda_module

    table = FixtureLatestPricesTable(fixture_items())
    provider = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type=FRESHNESS,
        clock=lambda: AS_OF,
    )
    service = portfolio_service_with_four_assets()
    api = handler(
        service,
        price_provider=provider,
        price_max_age_by_asset={},
        clock=lambda: AS_OF,
    )
    response = api({
        "httpMethod": "GET",
        "path": "/portfolios/p-tv2/pnl",
        "requestContext": {"authorizer": {"claims": {"sub": "alice"}}},
    })

    assert response["statusCode"] == 200
    body = json.loads(response["body"])
    assert {key: Decimal(value) for key, value in body["asset_market_values"].items()} == {
        "crypto:BTC": Decimal("9500"),
        "crypto:ETH": Decimal("3200"),
        "stock:AAPL": Decimal("1600"),
        "stock:TSLA": Decimal("640"),
    }
    assert Decimal(body["total_asset_market_value"]) == Decimal("14940")
    assert Decimal(body["remaining_cost_basis"]) == Decimal("13200")
    assert Decimal(body["realized_pnl"]) == Decimal("40")
    assert Decimal(body["unrealized_pnl"]) == Decimal("1740")
    assert Decimal(body["unrealized_roi_percent"]) == (
        Decimal("1740") / Decimal("13200") * Decimal("100")
    )
    assert set(body["asset_price_fetched_at"]) == set(ASSETS)
    assert set(body["asset_price_fetched_at"].values()) == {"2026-12-08T08:00:05Z"}

    snapshots = InMemorySnapshotRepository()
    monkeypatch.setattr(lambda_module, "_snapshot_dependencies", (
        service.repository, snapshots, provider,
    ))
    result = lambda_module.snapshot_lambda_handler(
        {"time": "2026-12-08T08:10:00Z"}, None,
    )

    assert result["outcomes"] == {"created": 1, "already_exists": 0, "skipped": 0}
    assert snapshots.list("p-tv2")[0].total_value == Decimal("14940")
    assert len(table.requests) == 8
    assert all(request["ConsistentRead"] is True for request in table.requests)
    assert {request["Key"]["asset_id"] for request in table.requests} == set(ASSETS)


@pytest.mark.parametrize(
    "error_code", [None, "AccessDeniedException", "ResourceNotFoundException"]
)
def test_dashboard_api_fails_closed_for_missing_or_unavailable_latest_prices(error_code):
    table = FixtureLatestPricesTable(items={}, error_code=error_code)
    provider = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type=FRESHNESS,
        clock=lambda: AS_OF,
    )
    service = PortfolioService(InMemoryPortfolioAccountRepository())
    service.create_portfolio(
        "p-missing", "Missing price", owner_id="alice",
        initial_cash=Decimal("100"),
    )
    service.create_transaction(Transaction(
        portfolio_id="p-missing",
        transaction_id="buy-aapl",
        asset_id="stock:AAPL",
        transaction_type="BUY",
        quantity=Decimal("1"),
        unit_price=Decimal("100"),
        fee=Decimal("0"),
        currency="USD",
        executed_at=AS_OF,
        created_at=AS_OF,
    ))
    api = handler(
        service,
        price_provider=provider,
        price_max_age_by_asset={},
        clock=lambda: AS_OF,
    )

    response = api({
        "httpMethod": "GET",
        "path": "/portfolios/p-missing/pnl",
        "requestContext": {"authorizer": {"claims": {"sub": "alice"}}},
    })

    assert response["statusCode"] == 503
    assert "total_asset_market_value" not in response["body"]
    assert "private AWS response" not in response["body"]


def test_live_smoke_does_not_query_dynamodb_when_sts_has_no_credentials():
    class MissingCredentialsSession:
        def client(self, service_name):
            assert service_name == "sts"

            class StsClient:
                @staticmethod
                def get_caller_identity():
                    raise NoCredentialsError(error_msg="no credentials")

            return StsClient()

        def resource(self, service_name):
            raise AssertionError(f"DynamoDB must not be queried: {service_name}")

    output = []
    result = run_smoke(
        environ={
            "AWS_REGION": "us-east-1",
            "LATEST_PRICES_TABLE_ARN": f"arn:aws:dynamodb:us-east-1:{'1' * 12}:table/LatestPrices",
            "STOCK_MAX_AGE_SECONDS": "900",
            "CRYPTO_MAX_AGE_SECONDS": "300",
        },
        session_factory=lambda **kwargs: MissingCredentialsSession(),
        emit=output.append,
    )

    assert result == 2
    assert output == [
        "AWS session unavailable: credentials are not configured; DynamoDB was not queried"
    ]


def test_live_smoke_compares_account_scope_and_reads_only_all_four_items():
    table = FixtureLatestPricesTable(fixture_items())
    table_arn = f"arn:aws:dynamodb:us-east-1:{'1' * 12}:table/LatestPrices"

    class Session:
        def client(self, service_name):
            assert service_name == "sts"
            return type("StsClient", (), {
                "get_caller_identity": lambda self: {"Account": "0" * 12},
            })()

        def resource(self, service_name):
            assert service_name == "dynamodb"
            return type("DynamoResource", (), {
                "Table": lambda self, reference: table if reference == table_arn else None,
            })()

    output = []
    result = run_smoke(
        environ={
            "AWS_REGION": "us-east-1",
            "LATEST_PRICES_TABLE_ARN": table_arn,
            "STOCK_MAX_AGE_SECONDS": "99999999",
            "CRYPTO_MAX_AGE_SECONDS": "99999999",
        },
        session_factory=lambda **kwargs: Session(),
        emit=output.append,
    )

    assert result == 0
    assert output[0].endswith("cross-account")
    assert output[-1] == (
        "Read-only LatestPrices smoke test passed for all four assets; no data was written"
    )
    assert all(("0" * 12) not in line and ("1" * 12) not in line for line in output)
    assert len(table.requests) == len(ASSETS)
    assert all(request["ConsistentRead"] is True for request in table.requests)
    assert all("put_item" not in request for request in table.requests)


def test_same_quote_refresh_makes_stale_portfolio_price_fresh():
    class ConditionalRefreshTable:
        def __init__(self, items):
            self.items = items
            self.meta = type("Meta", (), {})()
            self.meta.client = type("Client", (), {})()
            self.meta.client.exceptions = type("Exceptions", (), {
                "ConditionalCheckFailedException": type(
                    "ConditionalCheckFailedException", (Exception,), {}
                ),
            })()

        def put_item(self, *, Item, **kwargs):
            existing = self.items.get(Item["asset_id"])
            if existing is None:
                self.items[Item["asset_id"]] = dict(Item)
                return {}
            if existing["timestamp"] < Item["timestamp"]:
                self.items[Item["asset_id"]] = dict(Item)
                return {}
            raise self.meta.client.exceptions.ConditionalCheckFailedException()

        def update_item(self, *, Key, ExpressionAttributeValues, **kwargs):
            current = self.items[Key["asset_id"]]
            current["fetched_at"] = ExpressionAttributeValues[":fetched_at"]
            return {}

        def get_item(self, *, Key, **kwargs):
            row = self.items.get(Key["asset_id"])
            return {"Item": row} if row else {}

    rows = fixture_items()
    rows["stock:AAPL"]["fetched_at"] = "2026-12-08T07:40:05Z"
    table = ConditionalRefreshTable(rows)
    candidate = {
        **rows["stock:AAPL"],
        "price": Decimal(rows["stock:AAPL"]["price"]),
        "fetched_at": "2026-12-08T08:10:00Z",
    }

    result = LatestPricesRepository(table).save_price_with_status(candidate)

    assert result == "refreshed"
    assert rows["stock:AAPL"]["fetched_at"] == (
        "2026-12-08T08:10:00.000000Z"
    )
    now = datetime(2026, 12, 8, 8, 10, 5, tzinfo=timezone.utc)
    provider = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type=FRESHNESS,
        clock=lambda: now,
    )
    service = portfolio_service_with_four_assets()
    api = handler(
        service,
        price_provider=provider,
        price_max_age_by_asset={},
        clock=lambda: now,
    )

    response = api({
        "httpMethod": "GET",
        "path": "/portfolios/p-tv2/pnl",
        "requestContext": {"authorizer": {"claims": {"sub": "alice"}}},
    })

    assert response["statusCode"] == 200
    assert Decimal(json.loads(response["body"])["asset_market_values"]["stock:AAPL"]) == Decimal("1600")
