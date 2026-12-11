"""Authenticated API Gateway proxy handlers for the TV1 portfolio routes."""

from __future__ import annotations

import base64
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable
from urllib.parse import unquote
from uuid import uuid4

from .exceptions import (
    ConcurrentPortfolioUpdate,
    DuplicateTransactionError,
    InsufficientCashError,
    InsufficientHoldingError,
    MarketPriceError,
    PortfolioAlreadyExists,
    PortfolioStateConflict,
    ValidationError,
)
from .models import Transaction
from .service import PortfolioService


Clock = Callable[[], datetime]


def handler(
    service: PortfolioService,
    *,
    price_provider: object | None = None,
    price_max_age_by_asset: dict[str, object] | None = None,
    clock: Clock | None = None,
):
    """Return a Lambda handler; callers must configure an API Gateway authorizer.

    Identity is read only from the API Gateway authorizer context. Portfolio
    owner IDs are assigned from that identity and cannot be set in request JSON.
    """
    now = clock or (lambda: datetime.now(timezone.utc))

    def app(event: dict[str, object], context: object | None = None) -> dict[str, object]:
        method, path = _request_target(event)
        parts = _path_parts(path)
        if method == "OPTIONS":
            return _response(204)
        if not _known_route(parts):
            return _error(404, "route not found")

        principal = _principal(event)
        if principal is None:
            return _error(401, "authentication required")

        try:
            body = _parse_body(event)
            if parts == ["portfolios"]:
                if method == "GET":
                    owned = [
                        row for row in service.list_portfolios()
                        if row.owner_id == principal
                    ]
                    return _response(200, owned)
                if method == "POST":
                    _check_fields(
                        body,
                        {"portfolio_id", "name", "currency", "initial_cash"},
                        {"portfolio_id", "name"},
                    )
                    account = service.create_portfolio(
                        _required_text(body, "portfolio_id"),
                        _required_text(body, "name"),
                        currency=_optional_text(body, "currency", "USD"),
                        initial_cash=body.get("initial_cash", Decimal("0")),
                        owner_id=principal,
                    )
                    return _response(201, account)
                return _error(405, "method not allowed")

            if parts[0] == "transactions":
                if method != "POST":
                    return _error(405, "method not allowed")
                _check_fields(
                    body,
                    {
                        "portfolio_id", "transaction_id", "asset_id",
                        "transaction_type", "quantity", "unit_price", "fee",
                        "currency", "executed_at",
                    },
                    {"portfolio_id", "asset_id", "transaction_type", "quantity", "unit_price"},
                )
                portfolio_id = _required_text(body, "portfolio_id")
                account = _owned_portfolio(service, portfolio_id, principal)
                timestamp = now()
                if timestamp.utcoffset() is None or timestamp.utcoffset().total_seconds() != 0:
                    raise RuntimeError("configured clock must return a UTC datetime")
                executed_at = _optional_timestamp(body, "executed_at", timestamp)
                transaction = Transaction(
                    portfolio_id=portfolio_id,
                    transaction_id=_optional_text(body, "transaction_id", str(uuid4())),
                    asset_id=_required_text(body, "asset_id"),
                    transaction_type=_required_text(body, "transaction_type").upper(),
                    quantity=_decimal_value(body["quantity"], "quantity"),
                    unit_price=_decimal_value(body["unit_price"], "unit_price"),
                    fee=_decimal_value(body.get("fee", Decimal("0")), "fee"),
                    currency=_optional_text(body, "currency", account.currency),
                    executed_at=executed_at,
                    created_at=timestamp,
                )
                return _response(201, service.create_transaction(transaction))

            portfolio_id = _route_portfolio_id(parts, event)
            account = _owned_portfolio(service, portfolio_id, principal)
            if len(parts) == 2:
                if method == "PATCH":
                    _check_fields(body, {"name"}, {"name"})
                    return _response(
                        200,
                        service.rename_portfolio(
                            portfolio_id,
                            _required_text(body, "name"),
                        ),
                    )
                if method == "DELETE":
                    if body:
                        raise ValidationError("DELETE request body must be empty")
                    service.delete_portfolio(portfolio_id)
                    return _response(204)
                return _error(405, "method not allowed")

            if len(parts) == 3 and parts[2] == "pnl":
                if method != "GET":
                    return _error(405, "method not allowed")
                if not account.holdings:
                    return _response(
                        200,
                        service.get_valuation(
                            portfolio_id,
                            {},
                            portfolio_currency=account.currency,
                        ),
                    )
                if price_provider is None or price_max_age_by_asset is None:
                    return _error(503, "portfolio price service is not configured")
                if any(asset not in price_max_age_by_asset for asset in account.holdings):
                    return _error(503, "portfolio price freshness policy is incomplete")
                return _response(
                    200,
                    service.get_valuation_from_provider(
                        portfolio_id,
                        price_provider,
                        as_of=now(),
                        max_age_by_asset=price_max_age_by_asset,
                        portfolio_currency=account.currency,
                    ),
                )

            if len(parts) == 3 and parts[2] == "performance":
                if method != "GET":
                    return _error(405, "method not allowed")
                return _response(
                    200,
                    {
                        "portfolio_id": portfolio_id,
                        "snapshots": service.get_snapshots(portfolio_id),
                        "performance": service.get_snapshot_performance(portfolio_id),
                    },
                )
            return _error(404, "route not found")
        except PermissionError:
            return _error(403, "portfolio access denied")
        except KeyError:
            return _error(404, "portfolio not found")
        except (PortfolioAlreadyExists, PortfolioStateConflict,
                DuplicateTransactionError, InsufficientCashError,
                InsufficientHoldingError) as error:
            return _error(409, str(error))
        except ConcurrentPortfolioUpdate as error:
            return _error(409, str(error), retryable=True)
        except MarketPriceError as error:
            return _error(503, str(error))
        except (ValidationError, ValueError, TypeError, json.JSONDecodeError) as error:
            return _error(400, str(error))
        except Exception:
            return _error(500, "internal server error")

    return app


def _request_target(event: dict[str, object]) -> tuple[str, str]:
    request_context = event.get("requestContext") or {}
    http = request_context.get("http") if isinstance(request_context, dict) else None
    method = (
        http.get("method") if isinstance(http, dict)
        else event.get("httpMethod", "GET")
    )
    path = event.get("rawPath") or event.get("path") or event.get("resource") or ""
    return str(method).upper(), str(path).split("?", 1)[0]


def _path_parts(path: str) -> list[str]:
    parts = [unquote(part) for part in path.strip("/").split("/") if part]
    # REST API Gateway can include a stage prefix in event.path.
    if len(parts) > 1 and parts[0] not in {"portfolios", "transactions"}:
        if parts[1] in {"portfolios", "transactions"}:
            parts = parts[1:]
    return parts


def _known_route(parts: list[str]) -> bool:
    return (
        parts == ["portfolios"]
        or parts == ["transactions"]
        or (len(parts) == 2 and parts[0] == "portfolios")
        or (len(parts) == 3 and parts[0] == "portfolios" and parts[2] in {"pnl", "performance"})
    )


def _principal(event: dict[str, object]) -> str | None:
    context = event.get("requestContext")
    if not isinstance(context, dict):
        return None
    authorizer = context.get("authorizer")
    if not isinstance(authorizer, dict):
        return None
    identity = authorizer.get("lambda") or authorizer
    if not isinstance(identity, dict):
        return None
    claims = identity.get("claims")
    jwt = identity.get("jwt")
    jwt_claims = jwt.get("claims") if isinstance(jwt, dict) else None
    value = (
        identity.get("principalId")
        or identity.get("owner_id")
        or (claims.get("sub") if isinstance(claims, dict) else None)
        or (jwt_claims.get("sub") if isinstance(jwt_claims, dict) else None)
    )
    return value.strip() if isinstance(value, str) and value.strip() else None


def _parse_body(event: dict[str, object]) -> dict[str, object]:
    raw = event.get("body")
    if raw in (None, ""):
        return {}
    if not isinstance(raw, str):
        raise ValidationError("request body must be JSON text")
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as error:
            raise ValidationError("request body is not valid base64 UTF-8") from error
    value = json.loads(
        raw,
        parse_float=Decimal,
        parse_int=Decimal,
        parse_constant=lambda token: (_ for _ in ()).throw(
            ValueError(f"invalid JSON number: {token}")
        ),
    )
    if not isinstance(value, dict):
        raise ValidationError("request body must be a JSON object")
    return value


def _check_fields(
    body: dict[str, object],
    allowed: set[str],
    required: set[str],
) -> None:
    unknown = set(body) - allowed
    missing = required - set(body)
    if unknown:
        raise ValidationError(f"unknown request fields: {', '.join(sorted(unknown))}")
    if missing:
        raise ValidationError(f"missing required fields: {', '.join(sorted(missing))}")


def _required_text(body: dict[str, object], field: str) -> str:
    value = body.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_text(body: dict[str, object], field: str, default: str) -> str:
    if field not in body:
        return default
    return _required_text(body, field)


def _decimal_value(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a decimal value")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, str) and value.strip():
        try:
            result = Decimal(value.strip())
        except Exception as error:
            raise ValidationError(f"{field} must be a decimal value") from error
    else:
        raise ValidationError(f"{field} must be a decimal string or JSON number")
    if not result.is_finite():
        raise ValidationError(f"{field} must be finite")
    return result


def _optional_timestamp(
    body: dict[str, object],
    field: str,
    default: datetime,
) -> datetime:
    if field not in body:
        return default
    value = _required_text(body, field)
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValidationError(f"{field} must be an ISO 8601 timestamp") from error
    if timestamp.utcoffset() is None or timestamp.utcoffset().total_seconds() != 0:
        raise ValidationError(f"{field} must use UTC")
    return timestamp


def _route_portfolio_id(parts: list[str], event: dict[str, object]) -> str:
    if len(parts) < 2:
        raise ValidationError("portfolio ID is required")
    value = parts[1]
    if value.startswith("{"):
        params = event.get("pathParameters") or {}
        if isinstance(params, dict):
            value = params.get("id") or params.get("portfolio_id") or ""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("portfolio ID is required")
    return value


def _owned_portfolio(service: PortfolioService, portfolio_id: str, principal: str):
    account = service.get_portfolio(portfolio_id)
    if account.owner_id != principal:
        raise PermissionError("portfolio is not owned by the authenticated principal")
    return account


def _response(status: int, data: object | None = None) -> dict[str, object]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": "" if data is None else json.dumps(data, default=_json_default),
    }


def _error(
    status: int,
    message: str,
    *,
    retryable: bool | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {"error": message}
    if retryable is not None:
        body["retryable"] = retryable
    return _response(status, body)


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"unsupported response value: {type(value).__name__}")
