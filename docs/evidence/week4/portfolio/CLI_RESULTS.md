# Selected terminal results — 29 December 2026

Transcribed from the lab session. Identifiers unrelated to the test, credentials and tokens are omitted. Times are UTC+7.

| Step | Request | Observed response |
| --- | --- | --- |
| 10 | GET /portfolios without token | 401 Unauthorized |
| 14 | POST /portfolios | 201, portfolio-demo-001, USD 10000, version 0 |
| 16 | POST /transactions at 22:49:32 | 201, txn-buy-001, stock:AAPL, BUY 10 at 200, fee 1 |
| 19 | POST /transactions at 22:53:21 | 201, txn-sell-001, stock:AAPL, SELL 4 at 250, fee 1 |
| 23 | GET /portfolios after SELL | 200, cash 8998, quantity 6, average cost 200.1, remaining cost 1200.6, version 2 |
| 23 | GET /portfolios/portfolio-demo-001/pnl | 503, LatestPrices read access is not authorized |

A separate CLI GetItem probe for crypto:BTC returned AccessDeniedException. Lambda configuration showed LabRole. The API error does not identify which policy must change. The scheduled snapshot was not verified during this run.

## Follow-up results from TV1

- Lambda configuration referenced the TV2 LatestPrices table ARN. The stock and crypto limits were both 900 seconds.
- On 30 December, after TV2 reported the deployment, Cognito login succeeded and GET /portfolios returned HTTP 200. Portfolio portfolio-demo-001 still held 6 AAPL with USD 8,998 cash.
- GET /portfolios/portfolio-demo-001/pnl returned HTTP 503 with `LatestPrices record is stale`. The read reached the freshness check. No live valuation was confirmed.
