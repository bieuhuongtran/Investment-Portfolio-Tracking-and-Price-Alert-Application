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
