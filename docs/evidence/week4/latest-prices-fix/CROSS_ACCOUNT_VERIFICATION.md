# Cross-account verification status

## Status

Not performed against AWS in this session. No AWS identity, function,
DynamoDB row, or CloudWatch log was queried, and no screenshot or synthetic
AWS evidence was created. The reported account IDs, table ARN, role permission,
and previous collector invocation are supplied in the task and have not been
independently checked.

TV2 should run the account guard and deployment verification steps in
[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) from account `184727897271` in
`us-east-1`. Confirm the collector is `TV2-PriceCollector`, runtime
`python3.13`, and handler
`backend.collector.collector_lambda.lambda_handler` before upload.

## Expected observations

- STS account is `184727897271`.
- `LatestPrices` uses `asset_id` as its string partition key.
- The collector invocation response exposes both fetch counts and write
  outcomes. Four fetches do not by themselves prove four successful writes.
- `stock:AAPL` may keep the same provider `timestamp`; its `fetched_at` should
  advance only after a successful, non-cached fetch of the identical quote.
- `crypto:BTC` should contain valid positive USD price data and UTC timestamps.
- TV1's `LabRole` must be able to read the exact TV2 table item as currently
  configured. This permission is not changed by this PR.

## TV1 P&L retest

After TV2 confirms the row values and `fetched_at`, use the existing Cognito
session to call:

```text
GET /portfolios/portfolio-demo-001/pnl
```

The existing 900 second stock and crypto age limits remain active. A valid
fresh AAPL row should allow normal P&L calculation; genuinely stale, missing,
invalid, or inaccessible rows should continue to fail closed.
