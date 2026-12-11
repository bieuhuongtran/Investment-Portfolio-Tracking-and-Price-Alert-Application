# API Contract v1.0

## Portfolio API - TV1

| Method | Endpoint |
|---|---|
| GET | /portfolios |
| POST | /portfolios |
| PATCH | /portfolios/{id} |
| DELETE | /portfolios/{id} |
| POST | /transactions |
| GET | /portfolios/{id}/pnl |
| GET | /portfolios/{id}/performance |

## Market Data and Alerts API - TV2

| Method | Endpoint |
|---|---|
| GET | /prices/{symbol} |
| GET | /prices/{symbol}/history |
| GET | /alerts |
| POST | /alerts |
| PATCH | /alerts/{id} |
| DELETE | /alerts/{id} |
| GET | /alerts/history |

## Base URL

https://<api-id>.execute-api.us-east-1.amazonaws.com/<stage>

The real URL will be assigned after deployment.

## Constraints

- Validate all inputs.
- Protect write endpoints.
- Disambiguate stock and crypto symbols.
- Do not expose credentials.
- Return appropriate HTTP status codes.

## TV1 Local Handler Mapping

`backend/portfolio/api.py` implements the TV1 paths as an API Gateway Lambda
proxy handler. The POST `/portfolios` JSON object accepts `portfolio_id` and
`name`, with optional `currency` and `initial_cash`. PATCH `/portfolios/{id}`
accepts `name`. POST `/transactions` accepts `portfolio_id`, `asset_id`,
`transaction_type`, `quantity`, and `unit_price`, with optional
`transaction_id`, `fee`, `currency`, and UTC `executed_at`. Unknown fields are
rejected. Decimal amounts are serialized as decimal strings.

The handler obtains identity from API Gateway authorizer context (`sub`,
`principalId`, or `owner_id`); clients cannot assign `owner_id`. Reads are
scoped to the authenticated owner and item operations reject other owners.
This records the TV1 local implementation mapping; deployed authorizer
configuration and live API Gateway behavior remain to be integrated and
verified. `performance` returns snapshots and snapshot-derived metrics.
`pnl` uses a configured market-price provider and explicit per-asset freshness
policy when holdings exist.

Local status mapping: `201` for portfolio/transaction creation, `200` for
reads/rename, `204` for deletion, `400` for malformed or invalid input, `401`
when authorizer identity is absent, `403` for an ownership mismatch, `404` for
missing routes/items, `405` for unsupported methods, `409` for duplicate or
conflicting trades/portfolio state (with `retryable: true` on version
conflicts), and `503` when quote service/freshness data is unavailable.
