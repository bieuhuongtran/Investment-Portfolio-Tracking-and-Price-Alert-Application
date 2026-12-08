# Data Contract v1.0

## DynamoDB ownership

| Table | Partition Key | Sort Key | Owner |
|---|---|---|---|
| Portfolios | portfolio_id | None | TV1 |
| Transactions | portfolio_id | transaction_id | TV1 |
| PortfolioSnapshots | portfolio_id | timestamp | TV1 |
| LatestPrices | asset_id | None | TV2 |
| AlertRules | alert_id | None | TV2 |
| AlertHistory | alert_id | event_id | TV2 |

## Asset identifiers

- stock:AAPL
- stock:TSLA
- crypto:BTC
- crypto:ETH

## LatestPrices schema

- asset_id: String
- symbol: String
- asset_type: stock or crypto
- price: Decimal
- currency: USD
- timestamp: ISO 8601 UTC
- fetched_at: ISO 8601 UTC
- source: String

## Constraints

1. Prices must be positive.
2. Financial calculations use Decimal.
3. JSON monetary values use decimal strings.
4. Missing prices must not be replaced with zero.
5. Older data must not overwrite newer data.
6. Stale data must not trigger alerts.
7. Freshness depends on asset type and market hours.
8. TV2 owns LatestPrices writes.
9. TV1 reads LatestPrices.
10. Schema changes require agreement from both members.

## Alert policy

- Supported operators: GT and LT.
- Threshold must be positive.
- Notify on false-to-true transition.
- First-match notification is enabled.
- Disabled alerts must not publish.
- Minimize duplicate notifications.
- SNS Standard does not guarantee exactly-once delivery.
