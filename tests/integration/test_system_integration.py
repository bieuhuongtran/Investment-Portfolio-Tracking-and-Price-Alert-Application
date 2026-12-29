"""Cross-system workflow tests with fakes at the AWS service boundaries."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest
from botocore.exceptions import ClientError

from backend.alerts.alert_evaluation_service import AlertEvaluationService
from backend.alerts.alert_history_repo import AlertHistoryRepository
from backend.alerts.notification_worker import NotificationWorker
from backend.collector.price_collector import PriceCollector
from backend.market_data.market_data_service import MarketDataService
from backend.portfolio.accounts import InMemoryPortfolioAccountRepository
from backend.portfolio.api import handler as portfolio_api
from backend.portfolio.exceptions import MarketDataUnavailableError, MarketPriceError
from backend.portfolio.latest_prices import DynamoDBLatestPriceProvider
from backend.portfolio.models import Transaction
from backend.portfolio.read_adapter import PortfolioReadAdapter, PortfolioReadDenied
from backend.portfolio.service import PortfolioService
from backend.portfolio.snapshots import InMemorySnapshotRepository
from backend.storage.latest_prices_repo import LatestPricesRepository
from backend.storage.price_history_repo import PriceHistoryRepository


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
ASSET_AGES = {
    "stock": timedelta(minutes=15),
    "crypto": timedelta(minutes=5),
}


class MemoryLatestPricesTable:
    """Small DynamoDB boundary fake shared by collector and both consumers."""

    def __init__(self, items=None, error_code=None):
        self.items = {row["asset_id"]: dict(row) for row in (items or [])}
        self.error_code = error_code
        self.get_requests = []
        self.put_requests = []
        conditional_error = type("ConditionalCheckFailedException", (Exception,), {})
        self.meta = type("Meta", (), {})()
        self.meta.client = type("Client", (), {})()
        self.meta.client.exceptions = type("Exceptions", (), {
            "ConditionalCheckFailedException": conditional_error,
        })()

    def put_item(self, *, Item, **kwargs):
        self.put_requests.append({"Item": deepcopy(Item), **kwargs})
        self.items[Item["asset_id"]] = deepcopy(Item)
        return {}

    def get_item(self, *, Key, **kwargs):
        self.get_requests.append({"Key": dict(Key), **kwargs})
        if self.error_code:
            raise ClientError(
                {
                    "Error": {
                        "Code": self.error_code,
                        "Message": "private DynamoDB response detail",
                    }
                },
                "GetItem",
            )
        item = self.items.get(Key["asset_id"])
        return {"Item": deepcopy(item)} if item else {}


class MemoryS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, *, Bucket, Key, Body, ContentType):
        self.objects[(Bucket, Key)] = {
            "Body": Body,
            "ContentType": ContentType,
        }
        return {}


class FixtureStockProvider:
    def get_latest_price(self, symbol):
        assert symbol == "AAPL"
        return {
            "price": Decimal("120"),
            "currency": "USD",
            "timestamp": NOW.isoformat(),
            "fetched_at": NOW.isoformat(),
            "source": "fixture-stock-provider",
        }

    def get_historical_prices(self, symbol, *, interval, outputsize):
        assert (symbol, interval, outputsize) == ("AAPL", "1day", 30)
        return [{
            "timestamp": NOW.isoformat(),
            "open": Decimal("119"),
            "high": Decimal("121"),
            "low": Decimal("118"),
            "close": Decimal("120"),
            "volume": Decimal("100"),
        }]


class FixtureKrakenProvider:
    def get_latest_price(self, symbol):
        assert symbol == "BTCUSDT"
        return {
            "price": Decimal("46000"),
            "currency": "USD",
            "timestamp": NOW.isoformat(),
        }

    def get_historical_prices(self, symbol, *, interval, limit):
        assert (symbol, interval, limit) == ("BTCUSDT", "1d", 30)
        return [{
            "timestamp": NOW.isoformat(),
            "open": Decimal("45500"),
            "high": Decimal("46500"),
            "low": Decimal("45000"),
            "close": Decimal("46000"),
            "volume": Decimal("2"),
        }]


class MemoryAlertHistory:
    """Fake for the DynamoDB history persistence boundary."""

    def __init__(self):
        self.events = {}
        self.validator = AlertHistoryRepository(table=None)

    def create_event(self, event):
        prepared = self.validator._prepare_event(event)
        key = (prepared["alert_id"], prepared["event_id"])
        if key in self.events:
            return False
        self.events[key] = prepared
        return True

    def get_pending_events(self, limit=25):
        return [
            deepcopy(event)
            for event in self.events.values()
            if event["notification_status"] == "PENDING"
        ][:limit]

    def reserve_notification_attempt(self, alert_id, event_id):
        event = self.events.get((alert_id, event_id))
        if (
            event is None
            or event["notification_status"] != "PENDING"
            or event.get("attempts", 0) >= 3
        ):
            return None
        event["attempts"] = event.get("attempts", 0) + 1
        event["notification_lock_token"] = f"lock-{event_id}"
        event["notification_lease_until"] = (
            datetime.now(timezone.utc) + timedelta(minutes=5)
        ).isoformat()
        return deepcopy(event)

    def update_notification_status(
        self, alert_id, event_id, new_status, *, lock_token
    ):
        event = self.events.get((alert_id, event_id))
        if (
            event is None
            or event["notification_status"] != "PENDING"
            or event.get("notification_lock_token") != lock_token
        ):
            return None
        event["notification_status"] = new_status
        event.pop("notification_lock_token", None)
        event.pop("notification_lease_until", None)
        return deepcopy(event)


class MemoryAlertRules:
    """Fake for the DynamoDB AlertRules repository boundary."""

    def __init__(self, rule):
        self.rules = {rule["alert_id"]: deepcopy(rule)}

    def get_rule(self, alert_id):
        rule = self.rules.get(alert_id)
        return deepcopy(rule) if rule else None

    def list_active_rules(self, limit=100):
        return [
            deepcopy(rule)
            for rule in self.rules.values()
            if rule.get("enabled") and rule.get("status") == "ACTIVE"
        ][:limit]

    def transact_trigger(
        self, *, alert_id, owner_id, updates, expected_version, event,
        history_repo,
    ):
        rule = self.rules.get(alert_id)
        if (
            rule is None
            or rule["owner_id"] != owner_id
            or rule["version"] != expected_version
        ):
            return False
        if not history_repo.create_event(event):
            return False
        self.rules[alert_id] = {
            **rule,
            **deepcopy(updates),
            "version": rule["version"] + 1,
        }
        return True

    def update_rule(self, *, alert_id, owner_id, updates, expected_version):
        rule = self.rules.get(alert_id)
        if (
            rule is None
            or rule["owner_id"] != owner_id
            or rule["version"] != expected_version
        ):
            return None
        self.rules[alert_id] = {
            **rule,
            **deepcopy(updates),
            "version": rule["version"] + 1,
        }
        return deepcopy(self.rules[alert_id])


class MemorySNS:
    def __init__(self):
        self.published = []

    def publish(self, **kwargs):
        self.published.append(deepcopy(kwargs))
        return {"MessageId": f"message-{len(self.published)}"}


def _collect_aapl_and_btc(table):
    collector = PriceCollector(
        market_data_service=MarketDataService(
            kraken_provider=FixtureKrakenProvider()
        ),
        stock_provider=FixtureStockProvider(),
        latest_prices_repo=LatestPricesRepository(table),
        price_history_repo=PriceHistoryRepository(
            MemoryS3(), bucket_name="system-integration-fixtures"
        ),
    )
    aapl = collector.collect_asset(
        "stock:AAPL", collector.ASSETS["stock:AAPL"]
    )
    btc = collector.collect_asset(
        "crypto:BTC", collector.ASSETS["crypto:BTC"]
    )
    assert aapl["status"] == btc["status"] == "SUCCESS"
    return collector


def _portfolio_service_with_aapl():
    service = PortfolioService(InMemoryPortfolioAccountRepository())
    service.create_portfolio(
        "portfolio-a", "Integration portfolio", owner_id="alice",
        initial_cash=Decimal("5000"),
    )
    return service


def _auth_event(method, path, owner, body=None):
    event = {
        "httpMethod": method,
        "path": path,
        "requestContext": {
            "authorizer": {"claims": {"sub": owner}},
        },
    }
    if body is not None:
        event["body"] = json.dumps(body)
    return event


def _aapl_alert_rule():
    return {
        "alert_id": "alert-aapl-1",
        "owner_id": "alice",
        "asset_id": "stock:AAPL",
        "asset_symbol": "AAPL",
        "asset_type": "stock",
        "alert_type": "ONE_TIME",
        "operator": "GTE",
        "threshold": Decimal("115"),
        "currency": "USD",
        "enabled": True,
        "status": "ACTIVE",
        "condition_met": False,
        "cooldown_seconds": 60,
        "last_triggered_at": None,
        "version": 1,
    }


def test_collector_latestprices_portfolio_snapshot_alert_and_sns_flow(monkeypatch):
    import backend.portfolio.lambda_handlers as portfolio_handlers

    table = MemoryLatestPricesTable()
    _collect_aapl_and_btc(table)
    assert set(table.items) == {"stock:AAPL", "crypto:BTC"}
    assert table.items["stock:AAPL"]["price"] == Decimal("120")
    assert table.items["stock:AAPL"]["fetched_at"].endswith("Z")

    provider = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type=ASSET_AGES,
        clock=lambda: NOW,
    )
    service = _portfolio_service_with_aapl()
    transaction_payload = {
        "portfolio_id": "portfolio-a",
        "transaction_id": "buy-aapl-1",
        "asset_id": "stock:AAPL",
        "transaction_type": "BUY",
        "quantity": "10",
        "unit_price": "100",
        "fee": "0",
    }
    api = portfolio_api(
        service,
        price_provider=provider,
        price_max_age_by_asset={},
        clock=lambda: NOW,
    )

    created = api(_auth_event("POST", "/transactions", "alice", transaction_payload))
    duplicate = api(_auth_event("POST", "/transactions", "alice", transaction_payload))
    assert created["statusCode"] == 201
    assert duplicate["statusCode"] == 409
    assert len(service.get_transactions("portfolio-a")) == 1

    reads_before_other_user = len(table.get_requests)
    denied = api(_auth_event("GET", "/portfolios/portfolio-a/pnl", "bob"))
    assert denied["statusCode"] == 403
    assert len(table.get_requests) == reads_before_other_user

    pnl = api(_auth_event("GET", "/portfolios/portfolio-a/pnl", "alice"))
    assert pnl["statusCode"] == 200
    pnl_body = json.loads(pnl["body"])
    assert Decimal(pnl_body["remaining_cost_basis"]) == Decimal("1000")
    assert Decimal(pnl_body["asset_market_values"]["stock:AAPL"]) == Decimal("1200")
    assert Decimal(pnl_body["unrealized_pnl"]) == Decimal("200")
    assert Decimal(pnl_body["unrealized_roi_percent"]) == Decimal("20")
    assert table.get_requests[-1] == {
        "Key": {"asset_id": "stock:AAPL"},
        "ConsistentRead": True,
    }

    read_adapter = PortfolioReadAdapter(service.repository)
    assert read_adapter.get_portfolio(
        owner_id="alice", portfolio_id="portfolio-a"
    ).open_asset_ids == ("stock:AAPL",)
    with pytest.raises(PortfolioReadDenied):
        read_adapter.get_portfolio(owner_id="bob", portfolio_id="portfolio-a")

    snapshots = InMemorySnapshotRepository()
    monkeypatch.setattr(
        portfolio_handlers,
        "_snapshot_dependencies",
        (service.repository, snapshots, provider),
    )
    snapshot_result = portfolio_handlers.snapshot_lambda_handler(
        {"time": NOW.isoformat()}, None
    )
    assert snapshot_result["outcomes"] == {
        "created": 1, "already_exists": 0, "skipped": 0,
    }
    assert snapshots.list("portfolio-a")[0].total_value == Decimal("1200")

    sold = api(_auth_event("POST", "/transactions", "alice", {
        "portfolio_id": "portfolio-a",
        "transaction_id": "sell-aapl-1",
        "asset_id": "stock:AAPL",
        "transaction_type": "SELL",
        "quantity": "2",
        "unit_price": "110",
        "fee": "0",
    }))
    assert sold["statusCode"] == 201
    after_sell = json.loads(
        api(_auth_event("GET", "/portfolios/portfolio-a/pnl", "alice"))["body"]
    )
    assert Decimal(after_sell["realized_pnl"]) == Decimal("20")
    assert Decimal(after_sell["remaining_cost_basis"]) == Decimal("800")
    assert Decimal(after_sell["asset_market_values"]["stock:AAPL"]) == Decimal("960")
    assert Decimal(after_sell["unrealized_pnl"]) == Decimal("160")
    assert Decimal(after_sell["unrealized_roi_percent"]) == Decimal("20")
    assert Decimal(after_sell["total_pnl"]) == Decimal("180")

    rules = MemoryAlertRules(_aapl_alert_rule())
    history = MemoryAlertHistory()
    alert_service = AlertEvaluationService(
        rules_repo=rules,
        prices_repo=LatestPricesRepository(table),
        history_repo=history,
    )
    triggered = alert_service.evaluate_alert(
        "alert-aapl-1", "alice", market_is_open=True, now=NOW
    )
    repeated_evaluation = alert_service.evaluate_alert(
        "alert-aapl-1", "alice", market_is_open=True, now=NOW
    )
    assert triggered["should_trigger"] is True
    assert triggered["rule"]["enabled"] is False
    assert triggered["rule"]["status"] == "TRIGGERED"
    assert repeated_evaluation["reason"] == "rule_disabled"
    assert len(history.events) == 1
    event = next(iter(history.events.values()))
    assert event["price"] == Decimal("120")
    assert event["notification_status"] == "PENDING"

    sns = MemorySNS()
    worker = NotificationWorker(history, sns, "arn:aws:sns:us-east-1:000000000000:fixture")
    delivery = worker.process_pending_events()
    second_delivery = worker.process_pending_events()
    assert delivery["sent"] == 1
    assert second_delivery["total"] == 0
    assert len(sns.published) == 1
    assert history.events[(event["alert_id"], event["event_id"])][
        "notification_status"
    ] == "SENT"


@pytest.mark.parametrize("failure", ["missing", "stale", "AccessDeniedException", "ResourceNotFoundException"])
def test_missing_stale_and_dynamodb_failures_fail_closed(failure):
    if failure == "missing":
        table = MemoryLatestPricesTable()
    elif failure == "stale":
        stale = {
            "asset_id": "stock:AAPL",
            "symbol": "AAPL",
            "asset_type": "stock",
            "price": Decimal("120"),
            "currency": "USD",
            "timestamp": (NOW - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
            "fetched_at": (NOW - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
            "source": "fixture",
        }
        table = MemoryLatestPricesTable([stale])
    else:
        table = MemoryLatestPricesTable(error_code=failure)

    service = _portfolio_service_with_aapl()
    service.create_transaction(Transaction(
        portfolio_id="portfolio-a",
        transaction_id="buy-aapl-1",
        asset_id="stock:AAPL",
        transaction_type="BUY",
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        fee=Decimal("0"),
        currency="USD",
        executed_at=NOW - timedelta(days=1),
        created_at=NOW - timedelta(days=1),
    ))
    provider = DynamoDBLatestPriceProvider(
        table,
        max_age_by_asset_type=ASSET_AGES,
        clock=lambda: NOW,
    )
    api = portfolio_api(
        service,
        price_provider=provider,
        price_max_age_by_asset={},
        clock=lambda: NOW,
    )
    response = api(_auth_event("GET", "/portfolios/portfolio-a/pnl", "alice"))
    assert response["statusCode"] == 503
    assert "total_asset_market_value" not in response["body"]
    assert "private DynamoDB response detail" not in response["body"]

    rules = MemoryAlertRules(_aapl_alert_rule())
    history = MemoryAlertHistory()
    alert_service = AlertEvaluationService(
        rules_repo=rules,
        prices_repo=LatestPricesRepository(table),
        history_repo=history,
    )
    if failure == "missing":
        alert_result = alert_service.evaluate_alert(
            "alert-aapl-1", "alice", market_is_open=True, now=NOW
        )
        assert alert_result["reason"] == "quote_not_found"
    elif failure == "stale":
        alert_result = alert_service.evaluate_alert(
            "alert-aapl-1", "alice", market_is_open=True, now=NOW
        )
        assert alert_result["reason"] == "stale"
    else:
        batch = alert_service.evaluate_active_rules(now=NOW)
        assert batch["failed"] == 1
        assert batch["details"][0]["error_type"] == "ClientError"
        assert "private DynamoDB response detail" not in str(batch)
    assert not history.events
