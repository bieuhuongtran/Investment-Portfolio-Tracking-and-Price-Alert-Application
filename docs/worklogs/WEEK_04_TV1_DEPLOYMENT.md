# Week 4 — Portfolio deployment and transaction verification

Trần Biểu Hương (TV1) · 29 December 2026 · AWS Academy Learner Lab · us-east-1

[Setup checkpoint](https://github.com/bieuhuongtran/Investment-Portfolio-Tracking-and-Price-Alert-Application/commit/b710784b527f817a2c10596844ed6f9bc67fb51c) · [Evidence index](../evidence/week4/portfolio/README.md)

CloudFormation created the TV1-Portfolio-Week4 stack with 20 resources. The dev API accepted authenticated portfolio requests. The authenticated valuation request returned HTTP 503. The snapshot schedule remained disabled.

## Verification timeline

Times use UTC+7. The BUY and SELL entries are simulated transactions recorded in the deployed application. Prices were supplied in the test requests.

| Time | Observation | Evidence |
| --- | --- | --- |
| 22:33:36 | GET /portfolios without a token returned 401. | [CLI notes](../evidence/week4/portfolio/CLI_RESULTS.md) |
| Before creation | Cognito login succeeded. GET /portfolios returned 200 and an empty list. | [Authenticated response](../evidence/week4/portfolio/13_api_authenticated.png) |
| 22:45:48 | POST /portfolios returned 201. DynamoDB later showed USD 10,000 and zero transactions. | [Initial state](../evidence/week4/portfolio/15_dynamodb_portfolio.png) |
| 22:49:32 | BUY 10 AAPL at USD 200 with a USD 1 fee. Cash fell to USD 7,999. | [BUY](../evidence/week4/portfolio/18_dynamodb_transactions.png) |
| 22:53:21 | SELL 4 AAPL at USD 250 with a USD 1 fee. Cash rose to USD 8,998. | [Final state](../evidence/week4/portfolio/20_portfolio_after_sell.png) |
| 22:54:40 | DynamoDB scan returned both transaction IDs. | [Ledger](../evidence/week4/portfolio/21_transaction_history.png) |

## Reconciliation and open work

The final portfolio response showed 6 shares with USD 1,200.60 remaining cost basis. The expected realized gain is 4 × (250 − 200.10) − 1 = **USD 198.60**. This is a manual check. The P&L endpoint could not confirm the result or value the remaining shares.

## Follow-up on 30 December 2026

The [Folio demo](../../frontend/folio-tv1/README.md) runs locally against the dev API. It keeps cash, holdings and transactions visible when market valuation is unavailable.

After TV2 reported deploying the collector fix, TV1 signed in and read the portfolio list (HTTP 200). The valuation endpoint returned HTTP 503 with a stale record error. The response changed from the earlier access denial. The latest observed request still failed the 900-second freshness check. See the [terminal results](../evidence/week4/portfolio/CLI_RESULTS.md).

1. Compare AAPL fetched_at with UTC at the time of the request and check the collector schedule and logs.
2. Retest valuation with a fresh AAPL quote and reconcile the result.
3. Verify snapshot creation and stored values before enabling scheduled runs.
