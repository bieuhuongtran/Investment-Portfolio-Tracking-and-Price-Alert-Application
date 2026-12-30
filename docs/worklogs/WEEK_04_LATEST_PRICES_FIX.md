# Week 4: LatestPrices freshness fix

## Scope and baseline

Worked on `fix/week4-latest-prices-freshness` in an isolated worktree. The
branch keeps `origin/main` and the fetched `origin/feature/market-alert`
history; `origin/feature/portfolio-week4` was reviewed and left untouched.
The clean `feature/portfolio-week4` TV1 worktree remained unchanged. Existing
uncommitted fix work in the dedicated fix worktree was reviewed, preserved,
and completed before it was committed.

The fix addresses the collector write path and its reporting. Portfolio
freshness remains based on `fetched_at`, and the 900 second limits remain
unchanged.

## Root cause

The code path confirms the repeated-quote failure mode: Twelve Data returns a
market `timestamp` that can remain the same for the latest daily quote, while
`fetched_at` is newly set after a successful request. The old repository only
put an item when `timestamp` was missing or strictly newer. An equal timestamp
therefore left the old `fetched_at` in DynamoDB, and TV1 correctly rejected it
once it exceeded the configured age.

This is confirmed from repository code and covered by local regression tests.
The Lambda and DynamoDB rows in account `184727897271` were not queried in this
session, so the live row and account configuration still need TV2 verification.
See [ROOT_CAUSE.md](../evidence/week4/latest-prices-fix/ROOT_CAUSE.md).

## Changes

- Conditional LatestPrices outcomes now distinguish insert, newer quote
  update, same-quote freshness refresh, older quote, unchanged quote,
  conflicting quote, and failed write.
- Same-timestamp refresh changes only `fetched_at`, and only when all quote
  identity/value fields match and the incoming successful-fetch time is later.
- Strongly consistent rereads classify failed conditional writes without
  replacing a concurrent newer quote.
- The existing boolean `save_price` method remains available.
- Collector responses and structured logs separate provider fetch success
  from LatestPrices write outcomes.
- Added TV2 Lambda packaging for Python 3.13 Linux x86_64 and a deployment and
  rollback guide. No AWS deployment was performed.

## Validation

- Full suite: 503 passed, 1 skipped.
- Focused freshness/collector/portfolio integration set: 79 passed.
- Backend branch-aware coverage: 83% (3,147 statements; 1,106 branches).
- `compileall`, `pip check`, SAM lint validation, and SAM build passed.
- The one skipped test is the opt-in live DynamoDB test; it requires
  `RUN_AWS_INTEGRATION_TESTS=1` and was intentionally not run against AWS.
- See [TEST_RESULTS.md](../evidence/week4/latest-prices-fix/TEST_RESULTS.md).

## Deployment state and TV1 retest

The package was built locally at
`lambda_build/tv2_price_collector/TV2-PriceCollector.zip`. AWS state remains
unchanged. TV2 should use the account guard, back up the current function
package, deploy, invoke, and verify the AAPL/BTC rows using
[DEPLOYMENT_GUIDE.md](../evidence/week4/latest-prices-fix/DEPLOYMENT_GUIDE.md).

After TV2 verifies the refresh, TV1 can repeat P&L with its existing
authenticated session:

```powershell
$headers = @{ Authorization = $env:COGNITO_ID_TOKEN }
Invoke-RestMethod -Method Get `
  -Uri "$env:PORTFOLIO_API_BASE/portfolios/portfolio-demo-001/pnl" `
  -Headers $headers
```

`PORTFOLIO_API_BASE` should include the deployed API stage, and the token must
come from the existing Cognito login flow. A stale quote must still return the
existing freshness error; this change does not relax TV1 validation.
