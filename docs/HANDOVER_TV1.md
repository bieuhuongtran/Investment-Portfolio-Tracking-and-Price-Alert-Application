# TV1 Handover for Codex

## Purpose and Current State

This is a course project for a serverless investment portfolio tracker and
price-alert application. It tracks simulated stock and cryptocurrency
transactions, calculates portfolio value and profit/loss, stores market
history, and can issue conditional price alerts. It does not execute real
trades.

Work is on `feature/portfolio`. This handover records the implementation as
it exists and the verification actually run; the preservation commit is not
an end-to-end acceptance or production-readiness claim.

## Member Responsibilities

| Member | Scope |
|---|---|
| TV1 / Member 1 | Portfolio management, simulated BUY/SELL ledger, cost basis, realized/unrealized PnL, portfolio valuation/snapshots, performance and risk analytics, optimization, TV1 API and portfolio data ownership |
| TV2 / Member 2 | Market-data collection/normalization, provider integrations, LatestPrices and price-history writes, alert rules/evaluation/history, scheduled collection, SNS notifications and related monitoring/recovery |

Contract ownership: TV1 owns `Portfolios`, `Transactions`, and
`PortfolioSnapshots`; TV2 owns writes to `LatestPrices`, `AlertRules`, and
`AlertHistory`. TV1 should read TV2's latest-price data through the adapter
boundary. No TV2 source was changed in this handover.

## Current Architecture

The project-level design in `README.md` is Web Dashboard -> API Gateway ->
portfolio/alert services -> DynamoDB; EventBridge triggers market collection,
which writes price history/latest prices and evaluates alert rules before
SNS delivery. That is the target architecture, not evidence that these AWS
resources have been deployed.

Current source is a Python package under `backend/portfolio/`:

- `models.py`, `transactions.py`, `holdings.py`, `cost_basis.py`, `accounts.py`:
  transaction/portfolio models, validation, weighted-average cost, CRUD, and
  the version-guarded portfolio-plus-ledger transaction repository.
- `pnl.py`, `valuation.py`, `service.py`: realized/unrealized PnL, valuation
  and service-level calculations, including portfolio CRUD and snapshot APIs.
- `snapshots.py`: in-memory and DynamoDB snapshot persistence and
  snapshot-derived performance metrics.
- `market_data.py`: latest-price provider protocol and in-memory provider
  used by tests.
- `repository.py`: transaction repository protocol, in-memory repository and
  DynamoDB transaction table adapter.
- `performance.py`: price-history validation, returns and performance metrics.
- `risk.py`: VaR, Expected Shortfall/CVaR and VaR backtesting.
- `optimization.py`: long-only Markowitz methods, efficient frontier and
  out-of-sample evaluation.
- `exceptions.py`: portfolio domain exceptions.
- `api.py`: local API Gateway proxy handler for TV1 portfolio routes, including
  authorizer-context ownership checks, validation, JSON encoding and HTTP error
  mapping. Deployment wiring is not included.

The `backend/market_data/` and `backend/alerts/` packages are currently
placeholders. No deployed Lambda entrypoint or end-to-end API-to-DynamoDB
integration exists.

## Implemented and Outstanding

### Implemented locally

- Decimal transaction validation, deterministic transaction ordering,
  duplicate protection, BUY/SELL processing and short-sale/oversell checks.
- Currency is retained on holdings; valuation and history aggregation reject
  mixed currencies because FX conversion is not implemented.
- Provider-based latest-price valuation checks missing prices and requires
  caller-supplied per-asset maximum age; stale, future and non-UTC timestamps
  are rejected.
- Performance, historical/parametric risk, optimization and synthetic
  evidence generation.
- Portfolio CRUD and a portfolio aggregate with cash, holdings, and version.
- DynamoDB `TransactWriteItems` for aggregate/ledger updates with version and
  transaction-ID conditions. This path is mock-tested; use
  `DynamoDBPortfolioAccountRepository` for trade writes.
- Portfolio snapshot creation/history and derived metrics through
  `InMemorySnapshotRepository` or `DynamoDBSnapshotRepository`.
- In-memory persistence and a DynamoDB **transaction** adapter with Decimal
  mapping, UTC timestamp serialization, pagination, strongly consistent
  queries and conditional duplicate protection.

### Incomplete or blocked

1. **API deployment integration remains.** The local handler implements the
   TV1 paths in `docs/contracts/API_CONTRACT.md`, derives ownership from API
   Gateway authorizer context, validates request shapes and maps HTTP errors.
   Actual API Gateway routes/authorizer configuration, Lambda wiring and live
   requests have not been tested.
2. **DynamoDB schema and live concurrency validation.** The account repository
   adds `name`, `currency`, `cash_balance`, `holdings`, and `version` attributes
   to the TV1-owned `Portfolios` item. These fields need migration/deployment
   agreement and have only fake-client tests; do not claim live AWS concurrency
   protection until tested against DynamoDB Local or an approved AWS table.
   The older `DynamoDBTransactionRepository` remains a ledger-only path and is
   not safe for portfolio trade writes.
3. **Real TV2 data is not verified.** Market-data tests use an in-memory
   provider. No live/latest-price or historical TV2 integration test ran.
4. **AWS is not deployed or live-tested.** No AWS resources were created or
   accessed; the DynamoDB adapter tests use a fake table.
5. **Ubuntu is not tested.** This implementation was tested on Windows only.
   The documented Ubuntu steps below are instructions, not a test result.
6. Analytics and optimization evidence uses deterministic synthetic data
   only. No live or approved historical market dataset has been validated.
7. Freshness limits are supplied by callers; market-hours-aware freshness
   policy is not implemented. Direct price-based valuation has no quote
   timestamp input.
8. Deposit/withdrawal cash flows and cash-flow-adjusted TWR/MWR are absent.
   Currency conversion, display/minor-unit rounding policy and API JSON
   serialization also remain to be designed.

## Design Decisions and Financial Methods

- Weighted-average cost is used; transactions are ordered by
  `(executed_at, created_at, transaction_id)`.
- BUY fees are capitalized into cost basis. SELL fees reduce net proceeds.
- Short selling is prohibited. Currency conversion is not assumed.
- Financial ledger values use `Decimal`; float financial inputs are rejected.
  Active Decimal context precision is 28. No agreed display quantization is
  applied. Statistical series and optimization use float64.
- Currency identity is checked across ledger, quote, portfolio and histories;
  for example, `USDT` is not silently treated as USD.

For BUY quantity `q`, unit price `p`, and fee `f`:

- Purchase cost added to basis = `q * p + f`.
- New average cost = `(old remaining basis + q * p + f) / (old quantity + q)`.

For SELL:

- Disposed cost basis = `sold quantity * current average cost`.
- Net proceeds = `sold quantity * sale price - fee`.
- Realized PnL = `net proceeds - disposed cost basis`.
- Remaining cost basis = prior basis minus disposed cost basis (zero when the
  position is fully closed).

For a holding valued at latest price `P`:

- Market value = `quantity * P`.
- Unrealized PnL = `market value - remaining cost basis`.
- Unrealized PnL percentage = `unrealized PnL / remaining cost basis * 100`
  (zero when basis is zero).
- Total PnL = realized PnL + unrealized PnL.

Performance measures use simple returns `P[t] / P[t-1] - 1`, log returns
`ln(P[t] / P[t-1])`, cumulative product returns, annualization based on the
caller-supplied periods/year, sample standard deviation, annualized volatility,
Sharpe and maximum drawdown. Portfolio returns apply lagged target weights.
Missing data is rejected or propagated per the explicit policy; there is no
automatic interpolation/fill.

Historical VaR is the requested quantile of horizon losses; historical ES/CVaR
is the mean of losses at or above that VaR threshold. Parametric VaR/ES assume
normal independent period returns and scale mean/volatility by the horizon.
The Kupiec POF test is available for exception counts. Monetary risk outputs
are converted to Decimal at 15 significant digits. VaR is not a maximum-loss
guarantee.

Markowitz inputs use annualized sample mean returns and covariance, long-only
weight bounds with weights summing to one, and validated covariance/solver
results. Available methods include equal-weight baseline, minimum variance,
maximum Sharpe, target return and efficient frontier. Out-of-sample
evaluation uses a chronological split and applies a configured rebalancing
transaction-cost assumption at the test boundary.

## Verification Results

Earlier baseline evidence from 2026-12-10, before snapshot/account follow-up:

```text
Command: .venv\Scripts\python.exe -m pytest -q
Result: 83 passed in 10.75s
Failures: 0
Skipped: 0
pip check: No broken requirements found.
Coverage run: 83 passed in 13.72s; measured wall time 18.460s.
```

Test counts: 83 collected unit/contract checks (76 portfolio module cases and
7 Data Contract cases); 0 real integration tests. A manual regression-focused
classification identifies 18 cases (14 portfolio ledger/currency cases plus
4 provider cases); these overlap the 83 and the tests are not separately
tagged by pytest markers. DynamoDB fake-table tests are unit tests, not AWS
integration tests.

Latest portfolio source coverage: **83% combined statement/branch coverage**,
with 83 tests passing in the coverage run. This figure is from
`docs/evidence/M1_FINAL/coverage_report.txt`, regenerated immediately before
staging this handover.

### Financial smoke test (actual service + in-memory repository)

The deterministic smoke run compares results with expected values and passed:

| Metric | Actual |
|---|---:|
| Initial purchase cost | 333 USD |
| Remaining quantity | 2 |
| Average cost | 111 USD |
| Remaining Cost Basis | 222 USD |
| Realized PnL | 38 USD |
| Market value at 160 USD | 320 USD |
| Unrealized PnL | 98 USD |
| Total PnL | 136 USD |
| Unrealized PnL percentage | 44.14414414414414414414414414% |

### Analytics evidence and limitations

All figures here use a deterministic synthetic 12-daily-return dataset, not
real market data. Inputs, parameters and dataset SHA-256 are in
`docs/evidence/M1_FINAL/environment.txt`.

- **Performance:** cumulative return 26.5175%; annualized return 13,868.94%;
  annualized volatility 33.8446%; Sharpe 14.8331; maximum drawdown -2%.
  The annualized return is extreme because a short synthetic sample is
  annualized and is not a forecast.
- **VaR / CVaR (ES):** 95% confidence, one-day horizon, 10,000 USD portfolio.
  Historical VaR 1.45% / 145 USD and historical ES 2.00% / 200 USD.
  Normal-parametric VaR 1.50684% / 150.68397 USD and ES 2.39772% /
  239.77185 USD. A 90% rolling historical VaR backtest had 1 exception in
  only 7 forecasts; that sample cannot establish model quality.
- **Markowitz optimization:** 8 daily returns for training and 4 for
  chronological out-of-sample testing; long-only, 2% annual risk-free rate,
  10 bps transaction-cost assumption. The equal-weight test total return was
  5.30295125%; minimum-variance and maximum-Sharpe returns were about 3.47818%
  on this tiny synthetic sample. The 15-point frontier was generated. These
  results are not evidence of investment performance or outperformance.

## API Integration and Cloud Readiness

The API Contract lists TV1 routes for portfolio CRUD, transactions, PnL and
performance, and TV2 routes for prices and alerts. `backend/portfolio/api.py`
implements a local API Gateway proxy handler for TV1, including request
validation, response encoding, HTTP error mapping and ownership checks based
on API Gateway authorizer context. API Gateway route/authorizer deployment and
live requests remain unverified.

Cloud readiness is **PARTIAL**: DynamoDB account, ledger, and snapshot
repositories are mock-tested; no deployed Lambda wiring, IAM policy,
deployment template, schema migration, live-table test, or live API test exists.
No AWS deployment occurred. The latest follow-up verification is 97 tests passing;
see `evidence/week-1/PYTEST_RESULTS.txt` for that current result.

## Dependencies

Direct packages declared in `requirements.txt`:

`boto3`, `requests`, `python-dotenv`, `pytest`, `pytest-mock`, `coverage`,
`pydantic`, `numpy`, `pandas`, `scipy`, `matplotlib`.

`requirements.lock.txt` pins the resolved dependency set. The tested Windows
environment used Python 3.12.10, pytest 9.2.0, NumPy 2.5.5, Pandas 3.1.2,
SciPy 1.18.1, Matplotlib 3.11.2 and Coverage 7.18.0. `pip check` passed.

## Reproducing on a New Workstation

### Windows

Clone the `feature/portfolio` branch, open PowerShell in the repository root,
and use Python 3.12:

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\generate_m1_final_evidence.py
```

The first command should report Python 3.12.x. `.venv/` is ignored by Git.
If the venv already exists, do not recreate it unnecessarily.

### Ubuntu (instructions only; not yet verified)

Install Python 3.12 and its venv support, clone `feature/portfolio`, then run:

```bash
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock.txt
python -m pip check
python -m pytest -q
python scripts/generate_m1_final_evidence.py
```

The same lock/test/evidence commands have **not** been run on Ubuntu. Record
any platform-specific install or test failure rather than treating these
instructions as Linux validation.

### Useful test and review commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m coverage run --branch -m pytest -q
.\.venv\Scripts\python.exe -m coverage report --include=backend/portfolio/*
git status --short --branch
git diff --check
```

## Reports and Evidence

- Final acceptance and blocker matrix: `docs/reports/M1_03_FINAL_ACCEPTANCE.md`
- Earlier technical audit: `docs/reports/M1_02_PHASE1_TECHNICAL_AUDIT.md`
- Financial validation: `docs/reports/M1_01_FINANCIAL_VALIDATION.md`
- Portfolio acceptance: `docs/reports/M1_01_PORTFOLIO_ACCEPTANCE.md`
- Repository audit: `docs/reports/M1_00_REPOSITORY_AUDIT.md`
- Worklog: `docs/worklogs/M1_01_WORKLOG.md`
- Earlier Phase 1 test results: `docs/evidence/M1_01_PHASE1_TEST_RESULTS.txt`
- Latest test, coverage, environment, Git and smoke evidence:
  `docs/evidence/M1_FINAL/`
- Reproducible evidence script: `scripts/generate_m1_final_evidence.py`
- Shared contracts: `docs/contracts/API_CONTRACT.md` and
  `docs/contracts/DATA_CONTRACT.md`

## File Inventory for This Handover

Four previously tracked files have TV1/project-support changes:

- `.gitignore`
- `README.md`
- `requirements.txt`
- `requirements.lock.txt`

New TV1 files already in the worktree:

```text
backend/portfolio/cost_basis.py
backend/portfolio/exceptions.py
backend/portfolio/holdings.py
backend/portfolio/market_data.py
backend/portfolio/models.py
backend/portfolio/optimization.py
backend/portfolio/performance.py
backend/portfolio/pnl.py
backend/portfolio/repository.py
backend/portfolio/risk.py
backend/portfolio/service.py
backend/portfolio/transactions.py
backend/portfolio/valuation.py
tests/portfolio/test_dynamodb_repository.py
tests/portfolio/test_market_data_adapter.py
tests/portfolio/test_optimization.py
tests/portfolio/test_performance.py
tests/portfolio/test_portfolio_phase1.py
tests/portfolio/test_risk.py
scripts/generate_m1_final_evidence.py
docs/evidence/M1_01_PHASE1_TEST_RESULTS.txt
docs/evidence/M1_FINAL/coverage_report.txt
docs/evidence/M1_FINAL/efficient_frontier.csv
docs/evidence/M1_FINAL/efficient_frontier.png
docs/evidence/M1_FINAL/environment.txt
docs/evidence/M1_FINAL/financial_validation.csv
docs/evidence/M1_FINAL/git_status.txt
docs/evidence/M1_FINAL/optimization_results.csv
docs/evidence/M1_FINAL/performance_metrics.csv
docs/evidence/M1_FINAL/risk_backtest.csv
docs/evidence/M1_FINAL/risk_metrics.csv
docs/evidence/M1_FINAL/test_results.txt
docs/reports/M1_00_REPOSITORY_AUDIT.md
docs/reports/M1_01_FINANCIAL_VALIDATION.md
docs/reports/M1_01_PORTFOLIO_ACCEPTANCE.md
docs/reports/M1_02_PHASE1_TECHNICAL_AUDIT.md
docs/reports/M1_03_FINAL_ACCEPTANCE.md
docs/worklogs/M1_01_WORKLOG.md
docs/HANDOVER_TV1.md
```

The `.venv`, credentials, cache, temporary files and large external market
datasets are excluded. The environment template contains empty API-key and
AWS-related placeholders only; keep real credentials in local secure
configuration, never in the repository.

## Next Work, in Priority Order

1. Configure API Gateway routes and authorizer for the implemented TV1 handler;
   validate the deployed proxy integration.
2. Agree a durable portfolio/holdings version model and make oversell
   validation plus transaction writes concurrency-safe; add real persistence
   integration tests in an approved AWS test environment.
3. Agree the TV1 read contract and freshness/market-hours policy with TV2;
   verify latest and historical market data using an approved integration
   test source.
4. Run the locked dependency install and full suite on Ubuntu; add a Linux CI
   job if the project approves it.
5. Define monetary display rounding, portfolio snapshot and cash-flow/return
   semantics; add tests for the agreed behavior.
6. Reassess coverage gaps and complete API/data integration tests. Deploy to
   AWS only after explicit authorization and cloud-readiness review.

## Codex Continuation

On the personal computer, clone or fetch `feature/portfolio`, read this file
and the final acceptance report first, then verify `git status --short
--branch` before making changes. Continue only on TV1. Do not infer API/auth,
FX, market-hours, or concurrency semantics; resolve their listed blockers
with the team. Do not put credentials in the repository. Treat synthetic
analytics evidence as synthetic and do not claim AWS, TV2, or Ubuntu
validation until those checks are actually run.

## Week 1 Follow-up Audit — 2026-12-11

The remote `feature/portfolio` branch advanced to
`b332d679afcc2b28e7aabe76cf7c90e1e0ce921a` on 2026-12-10. The local branch
was fetched and fast-forwarded without resetting history. The pre-existing
local uncommitted tree was preserved in Git stash
`preserve pre-audit working tree before syncing remote` and was not applied
over the newer implementation.

The follow-up audit installed the pinned `requirements.lock.txt` into the
ignored `.venv`. It fixed headless efficient-frontier plotting by attaching a
Matplotlib Agg canvas and added `backend/portfolio/snapshots.py` with snapshot
creation, in-memory/DynamoDB snapshot repositories, ordered reads, and
snapshot-derived performance metrics. Four regression tests cover this new
behavior. The verified full suite is now 93 passed, 0 failed; `compileall`
and `pip check` pass. Captured output is under `evidence/week-1/`.

The implementation change is recorded in commit
`3a3682b805dde4730f3debb5cb43fa7d90244e91` at 2026-12-11 16:56:19 +07:00.

Portfolio CRUD and the atomic account/ledger repository are recorded in
`706053609c9162c931e0088b39c9d4096a6f6e2d` at 2026-12-11 17:12:19 +07:00.

This follow-up added portfolio CRUD at the service/repository layer and an
atomic, version-guarded DynamoDB portfolio-plus-ledger repository. The
2026-12-11 API continuation adds a local authenticated proxy handler and API
tests. DynamoDB still has only fake-client verification and its aggregate
attributes require migration agreement before AWS use. No live AWS
concurrency, live TV2 integration, AWS deployment, or Ubuntu verification is
claimed. The full traceability and current blockers are in
`evidence/week-1/REQUIREMENTS_TRACEABILITY.md`,
`evidence/week-1/TECHNICAL_AUDIT.md`, and
`evidence/week-1/KNOWN_LIMITATIONS.md`.
