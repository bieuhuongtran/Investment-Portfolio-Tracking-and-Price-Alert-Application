"""API Gateway Lambda cho phần TV2 (docs/contracts/API_CONTRACT.md).

Chỉ là lớp HTTP: ghi/đọc qua các repository sẵn có của TV2.
"""
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import unquote

import boto3
from boto3.dynamodb.conditions import Attr

from backend.alerts.alert_history_repo import AlertHistoryRepository
from backend.alerts.alert_rules_repo import AlertRulesRepository
from backend.market_data.freshness_validator import MarketDataFreshness
from backend.storage.latest_prices_repo import LatestPricesRepository

logger = logging.getLogger(__name__)

ASSETS = {"stock:AAPL": ("AAPL", "stock"), "stock:TSLA": ("TSLA", "stock"),
          "crypto:BTC": ("BTC", "crypto"), "crypto:ETH": ("ETH", "crypto")}
OPERATORS = {"GT", "GTE", "LT", "LTE"}
ALERT_TYPES = {"ONE_TIME", "REPEATING"}
HISTORY_FIELDS = ("alert_id", "event_id", "asset_id", "asset_symbol", "operator", "price",
                  "threshold", "currency", "triggered_at", "notification_status", "attempts")


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _asset(value):
    asset_id = unquote(value or "")
    if asset_id not in ASSETS:
        raise HttpError(400, "Unsupported asset")
    return asset_id


def _scan_owner(table, owner):
    kwargs, rows = {"FilterExpression": Attr("owner_id").eq(owner)}, []
    while True:
        page = table.scan(**kwargs)
        rows.extend(page.get("Items", []))
        if not page.get("LastEvaluatedKey"):
            return rows
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def get_price(prices, asset_id):
    symbol, kind = ASSETS[asset_id]
    base = {"asset_id": asset_id, "symbol": symbol, "asset_type": kind}
    try:
        quote = prices.get_price(asset_id)
        if quote is None:
            return {**base, "state": "missing"}
        # Cùng ngưỡng với AlertEngine: kiểm tra cả fetched_at và timestamp.
        fresh = all(MarketDataFreshness.evaluate(kind, quote[field])["is_fresh"]
                    for field in ("fetched_at", "timestamp"))
    except ValueError:
        return {**base, "state": "invalid"}
    return {**base, "price": quote["price"], "timestamp": quote["timestamp"],
            "fetched_at": quote["fetched_at"], "state": "fresh" if fresh else "stale"}


def get_history(s3, bucket, asset_id):
    today = datetime.now(timezone.utc)
    # Mỗi lần collector chạy ghi một file, nên chỉ liệt kê theo từng ngày.
    for back in range(7):
        prefix = f"price-history/{asset_id}/{today - timedelta(days=back):%Y/%m/%d}/"
        keys = [item["Key"]
                for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
                for item in page.get("Contents", [])]
        if keys:
            body = json.loads(s3.get_object(Bucket=bucket, Key=max(keys))["Body"].read())
            points = sorted(({"timestamp": c["timestamp"], "close": str(c["close"])}
                             for c in body["candles"]), key=lambda p: p["timestamp"])
            return {"stored_at": body.get("stored_at"), "points": points[-30:]}
    return {"stored_at": None, "points": []}


def _rule_fields(body):
    try:
        threshold = Decimal(str(body["threshold"]))
        cooldown = int(str(body.get("cooldown_seconds", 0)))
    except (KeyError, InvalidOperation, ValueError):
        raise HttpError(400, "Invalid threshold or cooldown") from None
    if not threshold.is_finite() or not Decimal("0.00000001") <= threshold <= Decimal("1000000000"):
        raise HttpError(400, "Threshold must be above 0 and at most 1,000,000,000")
    if not 0 <= cooldown <= 604800:
        raise HttpError(400, "Cooldown must be between 0 and 604800 seconds")
    if body.get("operator") not in OPERATORS or body.get("alert_type") not in ALERT_TYPES:
        raise HttpError(400, "Invalid operator or alert type")
    return {"operator": body["operator"], "alert_type": body["alert_type"],
            "threshold": threshold, "cooldown_seconds": cooldown}


def create_alert(rules, owner, body):
    asset_id = _asset(body.get("asset_id"))
    try:
        alert_id = str(uuid.UUID(body["alert_id"]))  # client gửi sẵn để thử lại không bị trùng
    except (KeyError, ValueError, TypeError, AttributeError):
        raise HttpError(400, "alert_id must be a UUID") from None
    symbol, kind = ASSETS[asset_id]
    item = {"alert_id": alert_id, "owner_id": owner, "asset_id": asset_id, "asset_symbol": symbol,
            "asset_type": kind, "currency": "USD", "enabled": True, "status": "ACTIVE",
            "condition_met": False, "last_triggered_at": None, **_rule_fields(body)}
    if not rules.create_rule(item):
        raise HttpError(409, "This alert already exists")
    return rules.get_rule(alert_id)


def _owned_rule(rules, owner, alert_id):
    rule = rules.get_rule(alert_id)
    if not rule or rule.get("owner_id") != owner or rule.get("status") == "DELETED":
        raise HttpError(404, "Alert not found")
    return rule


def change_alert(rules, owner, alert_id, body):
    _owned_rule(rules, owner, alert_id)
    action = body.get("action")
    if action == "pause":
        updates = {"enabled": False, "status": "DISABLED"}
    elif action == "resume":
        updates = {"enabled": True, "status": "ACTIVE", "condition_met": False}
    elif action == "edit":
        updates = {**_rule_fields(body), "condition_met": False}
    else:
        raise HttpError(400, "Invalid action")
    updated = rules.update_rule(alert_id, owner, updates, _version(body.get("version")))
    if updated is None:
        raise HttpError(409, "The alert changed. Reload and try again")
    return updated


def _version(value):
    try:
        version = int(str(value))
    except ValueError:
        raise HttpError(400, "Invalid version") from None
    if version < 1:
        raise HttpError(400, "Invalid version")
    return version


def route(event, rules, history, prices, s3, bucket):
    claims = ((event.get("requestContext") or {}).get("authorizer") or {}).get("claims") or {}
    owner = claims.get("sub")
    if not owner:
        raise HttpError(401, "Missing identity")
    method, resource = event.get("httpMethod"), event.get("resource")
    params = event.get("pathParameters") or {}
    body = {}
    if method in ("POST", "PATCH"):
        try:
            body = json.loads(event.get("body") or "")
        except ValueError:
            raise HttpError(400, "Body must be JSON") from None
        if not isinstance(body, dict):
            raise HttpError(400, "Body must be a JSON object")

    if method == "GET" and resource == "/prices/{symbol}":
        return 200, get_price(prices, _asset(params.get("symbol")))
    if method == "GET" and resource == "/prices/{symbol}/history":
        return 200, get_history(s3, bucket, _asset(params.get("symbol")))
    if method == "GET" and resource == "/alerts":
        rows = [r for r in _scan_owner(rules.table, owner) if r.get("status") != "DELETED"]
        return 200, sorted(rows, key=lambda r: r.get("created_at", ""), reverse=True)
    if method == "GET" and resource == "/alerts/history":
        rows = sorted(_scan_owner(history.table, owner),
                      key=lambda r: r.get("triggered_at", ""), reverse=True)[:100]
        return 200, [{k: r[k] for k in HISTORY_FIELDS if k in r} for r in rows]
    if method == "POST" and resource == "/alerts":
        return 201, create_alert(rules, owner, body)
    if method == "PATCH" and resource == "/alerts/{id}":
        return 200, change_alert(rules, owner, params.get("id"), body)
    if method == "DELETE" and resource == "/alerts/{id}":
        _owned_rule(rules, owner, params.get("id"))
        version = _version((event.get("queryStringParameters") or {}).get("version"))
        if rules.delete_rule(params.get("id"), owner, version) is None:
            raise HttpError(409, "The alert changed. Reload and try again")
        return 204, None
    raise HttpError(404, "Route not found")


def lambda_handler(event, context):
    try:
        db = boto3.resource("dynamodb")
        status, result = route(
            event,
            AlertRulesRepository(db.Table(os.environ["ALERT_RULES_TABLE"])),
            AlertHistoryRepository(db.Table(os.environ["ALERT_HISTORY_TABLE"])),
            LatestPricesRepository(db.Table(os.environ["LATEST_PRICES_TABLE"])),
            boto3.client("s3"),
            os.environ["PRICE_HISTORY_BUCKET"],
        )
    except HttpError as exc:
        status, result = exc.status, {"error": str(exc)}
    except Exception:
        logger.exception("TV2 API request failed")
        status, result = 500, {"error": "Internal error"}
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store",
                    "Access-Control-Allow-Origin": os.getenv("CORS_ALLOW_ORIGIN", "")},
        "body": "" if result is None else json.dumps(
            result, default=lambda v: str(v) if isinstance(v, Decimal) else None),
    }
