# Week 1 Technical Audit

## Repository and scope

The local branch was fast-forwarded to `origin/feature/portfolio` at
`b332d679afcc2b28e7aabe76cf7c90e1e0ce921a` after fetching. `main` has a
separate history and was not merged. `feature/market-alert` and `develop`
point to the shared foundation commit `0fd6dd1`; no TV2 implementation commit
was present in fetched refs. No files under `backend/market_data/` or
`backend/alerts/` were edited.

The follow-up implementation was committed as
`3a3682b805dde4730f3debb5cb43fa7d90244e91` at 2026-12-11 16:56:19 +07:00.
Portfolio CRUD and the atomic DynamoDB account repository were then committed
as `706053609c9162c931e0088b39c9d4096a6f6e2d` at 2026-12-11 17:12:19 +07:00.

The pre-audit local working changes were preserved in Git stash
`preserve pre-audit working tree before syncing remote` before fast-forwarding.
That stash remains available and was not force-applied over the newer remote
implementation.

## Architecture and source quality

TV1 code is a Python package under `backend/portfolio/`. Domain transactions
use `Decimal`, currency and UTC timestamp validation, and ledger-derived
holdings. Analytics use Pandas/NumPy/SciPy and float statistical series; they
are isolated from Decimal accounting. DynamoDB is behind repository adapters.
There is no deployed application/API wiring or infrastructure-as-code.

Portfolio CRUD is now available at the service/repository layer. The new
`DynamoDBPortfolioAccountRepository` maintains a portfolio aggregate and uses
`TransactWriteItems` to update it with the immutable transaction row. An
optimistic `version` condition protects concurrent writes, and a transaction
ID condition prevents duplicate ledger rows. A stale version is surfaced as
`ConcurrentPortfolioUpdate` for retry with the same transaction ID. The older
`DynamoDBTransactionRepository` still offers transaction-only conditional
writes; production trade writes must use the account repository.

The account path introduces TV1 attributes `name`, `currency`, `cash_balance`,
`holdings`, and `version` on the `Portfolios` item. The partition key remains
the shared contract's `portfolio_id`, but attribute migration/use against a
real table needs agreement and has not been run. Atomic behavior is verified
by fake-client request tests, not AWS concurrency tests.

Snapshot support was added in this audit. `PortfolioService` captures current
ledger-derived holdings, requires a complete price map and UTC timestamp,
stores an immutable value snapshot, and derives metrics from ordered
snapshots. `DynamoDBSnapshotRepository` uses the documented
`PortfolioSnapshots(portfolio_id, timestamp)` key and paginated consistent
queries. Snapshot values include held asset market value only; no cash ledger
or external-flow adjustment exists. Snapshot reads are not transactionally
consistent with concurrent ledger writes.

The efficient-frontier plotting helper previously selected Matplotlib's Tk
backend and failed without Tcl/Tk. It now constructs a `Figure` on the Agg
canvas, and the existing chart test passes in the headless environment.

## Financial and statistical checks

- Buy cost basis includes fees; weighted average is remaining cost divided by
  held quantity. Sale realized P&L subtracts fees and disposed average cost.
- Missing prices, invalid values, oversells, currency mismatches, duplicate
  IDs, malformed timestamps, invalid covariance, insufficient risk samples,
  and zero-volatility cases have local tests.
- Historical and parametric risk measures depend on the supplied returns and
  stated confidence/horizon. Parametric measures assume normal returns.
- Optimization is long-only with sum-to-one constraints, caller-supplied
  covariance, solver feasibility checks and chronological out-of-sample
  evaluation. Synthetic results are not investment forecasts.
- Snapshot-derived returns are based only on held-asset market value. They
  are not cash-flow-adjusted TWR or MWR.

## Verification

- Python: 3.12.10; pytest: 9.2.0; pinned lock install completed.
- `pip check`: no broken requirements.
- Pytest: **97 passed, 0 failed**, including four API tests and snapshot,
  account, transaction-cancellation, and local concurrency regression tests.
- `compileall -q backend tests scripts`: exit code 0.
- DynamoDB tests use fakes; no AWS test or deployment was performed.
- Full raw output and local timestamps: `PYTEST_RESULTS.txt`,
  `COMPILE_RESULTS.txt`, and `PIP_CHECK_RESULTS.txt`.

## Security review

At scan time, a value-redacted pattern scan covered textual tracked content
across 11 reachable local Git commits and 88 working-tree text files for AWS
access/secret assignments, GitHub token formats, and credential assignments.
It found zero matches and no trailing whitespace. Tracked credential filename
candidates contain only `.env.example`, with empty credential placeholders.
`.env`, `.aws`, `.venv`, caches, and temporary files are ignored. This pattern
scan is useful evidence but cannot prove the absence of every secret format.
No credential was exposed in this report.

## Findings

1. Missing scientific dependencies in the initial `.venv` prevented pytest
   collection; installing `requirements.lock.txt` resolved the import errors.
2. The existing plot test then exposed an implicit Tcl/Tk dependency; the Agg
   canvas change fixed the root cause.
3. Snapshot behavior was absent; snapshot capture, persistence adapters,
   history metrics, and four regression tests were added.
4. Portfolio CRUD and a version-guarded DynamoDB aggregate/ledger transaction
   path were added with regression tests. The 2026-12-11 follow-up adds a local
   authenticated API Gateway proxy handler and API tests. Deployed routes,
   authorizer configuration, schema migration agreement, and live cloud
   integration remain incomplete.

## R3 evidence limits

The evidence and its commit are pushed to the public feature branch, but the
project task did not give the exact start time of Week 1. Existing TV1 commit
`b332d67` is dated 2026-12-10 18:51:18 +07:00 and this audit runs on
2026-12-11. That is before the stated 2026-12-12 report deadline; the exact
Week 1 start-boundary cannot be confirmed from the supplied materials.
