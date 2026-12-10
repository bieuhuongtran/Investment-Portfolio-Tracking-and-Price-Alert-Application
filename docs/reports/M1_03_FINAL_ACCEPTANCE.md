# TV1 Final Technical and Acceptance Review

## Executive Result

**NOT READY FOR END-TO-END RELEASE** as a complete TV1 delivery. The local financial
core and analytics now have real tests and synthetic numerical evidence, but
the TV1 HTTP API is blocked by missing agreed request/response/auth design,
the DynamoDB adapter is not concurrency-safe for oversells, no real AWS/TV2
integration was run, and Ubuntu execution is unverified.

No TV2 module was edited and no AWS deployment or real-market-data claim was
made. This acceptance review preceded the separately authorized
TV1-only preservation/handover commit; that commit is not a claim that the
end-to-end system is complete.

## Environment and Test Results

- Branch: `feature/portfolio`
- Git HEAD: `0fd6dd1c1c2cae47e04ed2ec7fe4e4a76c7d962f`
- OS: Windows 10, Python 3.12.10 in `.venv`
- pytest: 9.2.0
- Full suite: **83 passed, 0 failed, 0 skipped**
- Normal full-suite time: pytest 10.75s in the latest evidence run
- Coverage run: **83 passed in 13.72s**; measured wall time 18.460s
- Portfolio source coverage: **83%** combined statement/branch coverage
- Compile check: PASS
- `pip check`: PASS
- Lock-file dry run: PASS; no local Conda/Linux file URL remains

Test classification: **83 unit/contract checks** (76 portfolio module cases
and 7 Data Contract checks), **0 integration tests**, and **18 explicitly
regression-focused cases** by manual review (14 portfolio ledger/currency
cases plus 4 market-data provider cases). Regression cases overlap the 83
total; they are not separately marked with pytest regression/integration
markers. Four DynamoDB repository tests use a fake table and are unit tests,
not AWS integration.

Coverage gaps in critical modules:

| Module | Coverage | Review note |
|---|---:|---|
| `performance.py` | 74% | Several invalid-input and missing-data branches remain untested |
| `optimization.py` | 78% | Some solver/configuration failure paths remain untested |
| `risk.py` | 87% | Some boundary/error branches remain untested |
| `service.py` | 80% | Date-filter and some provider/error paths remain untested |
| `transactions.py` | 80% | Some validation branches remain untested |
| `repository.py` | 92% | AWS behavior is mocked; not a live integration test |
| `market_data.py` | 93% | Historical-price provider deliberately remains TV2-dependent |

Core `holdings.py`, `pnl.py`, `valuation.py`, `models.py`, and
`exceptions.py` reported 100% in this run.

## Acceptance Matrix

| Requirement | Expected Result | Actual Result | Evidence | Status |
|---|---|---|---|---|
| A — Holdings, cost basis, transactions, PnL and valuation | Correct weighted-average cost, fees, transaction ordering, oversell/duplicate validation and currency consistency without implicit FX | Local financial core passes; `Holding` preserves currency and mismatched ledger/quote/portfolio currencies are rejected | Finance fixture below; `test_portfolio_phase1.py`; 32 portfolio financial tests | PASS for local core |
| A — Freshness and market-data boundary | Reject missing, stale, future and invalid-time quotes; honor agreed asset/market-hours policy | Provider validation requires caller-supplied per-asset max-age and rejects missing/stale/future/non-UTC quotes; market-hours policy and real TV2 adapter remain absent | `test_market_data_adapter.py`; Data Contract | PARTIAL |
| A/F — Transaction persistence | Durable persistence with safe duplicate and concurrent transaction handling | DynamoDB adapter supports Decimal/UTC mapping, pagination, strong reads and conditional duplicate protection; concurrent oversell remains query-then-write and non-atomic | Four fake-table tests; no live AWS call | PARTIAL |
| B — Performance analytics | Valid return/risk/performance metrics, proper time-series handling | Simple/log/cumulative/annualized returns, rolling mean, volatility, Sharpe, drawdown, equity curve and lagged-weight portfolio returns implemented; no fill/interpolation | 9 tests; synthetic output below | PASS for synthetic inputs |
| C — Risk analytics | VaR, expected shortfall and backtesting with explicit assumptions | Historical/parametric VaR, ES, rolling VaR, exceptions and Kupiec POF implemented; parametric method assumes normal/i.i.d. losses | 15 tests; synthetic output below | PASS for synthetic inputs |
| D — Portfolio optimization | Constrained optimization, frontier and out-of-sample comparison | Equal-weight, minimum variance, maximum Sharpe, target return, 15-point frontier, long-only constraints, covariance/solver checks and chronological OOS evaluation | 12 tests; synthetic 8/4 train/test output | PASS for synthetic inputs |
| E — TV1 HTTP API | API endpoints conform to an agreed request/response/auth contract | No handlers/framework exist; payload and auth/authorization contract is undefined; none was invented | [API Contract](../contracts/API_CONTRACT.md); source review | BLOCKED pending contract/design |
| E — TV2 integration | Real provider integration and freshness contract verified | Provider protocol only tested with an in-memory mock; no TV2 source changed | `test_market_data_adapter.py`; no real TV2 test | MOCK PASS; REAL NOT RUN |
| F — Cloud readiness | Approved runtime, least-privilege infrastructure and live persistence integration | Repository boundary exists; no Lambda handler, IAM policy, deployment template or live-table test | Source review; fake-table tests only | PARTIAL |
| G — Full testing | Test totals and statuses reported; no failing or skipped tests | 83 PASS, 0 FAIL, 0 SKIPPED; 76 portfolio unit/contract tests, 7 Data Contract tests and 0 real integration tests | `test_results.txt`; `coverage_report.txt` | PASS locally |
| H — Financial/numerical validation | Expected calculations independently reproduced and evidence retained | Financial smoke values match; deterministic synthetic performance/risk/optimization artifacts generated | `docs/evidence/M1_FINAL/` | PASS for synthetic evidence only |
| I — Reproducibility | Windows and Ubuntu test procedures/evidence | Windows Python 3.12.10 run completed; Ubuntu procedure documented but execution unavailable/unverified | `environment.txt`; `test_results.txt` | PARTIAL |
| J — Security, scope and Git | No secrets or `.venv`; no TV2 edits; whitespace/status reviewed | Credential-pattern search has no matches; `.venv` ignored; no tracked TV2 changes; Git diff check and untracked whitespace scan pass | Final Git/security checks below; `git_status.txt` | PASS for inspected worktree |

## Financial Validation

The script runs the actual `PortfolioService` with an in-memory repository,
then compares its output to independent expected values:

| Metric | Expected | Actual |
|---|---:|---:|
| Initial purchase cost | 333 USD | 333 USD |
| Average cost | 111 USD | 111 USD |
| Remaining quantity | 2 | 2 |
| Remaining cost basis | 222 USD | 222 USD |
| Realized PnL | 38 USD | 38 USD |
| Market value at 160 USD | 320 USD | 320 USD |
| Unrealized PnL | 98 USD | 98 USD |
| Total PnL | 136 USD | 136 USD |
| Unrealized PnL percentage | 44.14414414414414414414414414% | 44.14414414414414414414414414% |

Financial calculations use `Decimal` and reject float financial inputs.
Repeating average cost is tested at the active Decimal context precision of
28. No currency minor-unit quantization/display policy has been agreed.
Statistical analytics use float64; monetary VaR/ES amounts are converted back
to Decimal at 15 significant digits to avoid binary tail noise.

## Performance, Risk, and Optimization Evidence

Every result in this section is from deterministic synthetic data; none is
live-market evidence. Dataset SHA-256 and configuration are in
[`../evidence/M1_FINAL/environment.txt`](../evidence/M1_FINAL/environment.txt).

- Performance input: 12 daily synthetic returns; `periods_per_year=252`,
  annual risk-free rate 2%, rolling lookback 5. Cumulative return was
  26.5175%, annualized return 13,868.94% (extreme because a short synthetic
  sample is annualized), annualized volatility 33.8446%, Sharpe 14.8331,
  maximum drawdown -2.00%. This annualized return is not a forecast.
- Risk input: same 12-return synthetic stock series; portfolio value 10,000
  USD; 95% confidence; one-day horizon. Historical VaR 1.45% / 145 USD;
  historical ES 2.00% / 200 USD; normal-parametric VaR 1.50684% /
  150.68397 USD; normal-parametric ES 2.39772% / 239.77185 USD.
- Backtest: rolling historical VaR at 90%, lookback 5; 1 exception in 7
  forecast observations. The sample is too small to draw a reliable coverage
  conclusion; VaR is not a maximum-loss guarantee.
- Optimization: chronological 8-return training / 4-return test split; long
  only, weights sum to 1, 2% risk-free rate, 10 bps transaction-cost
  assumption. Equal-weight, minimum-variance, and maximum-Sharpe OOS metrics
  and weights are in `optimization_results.csv`. A 15-point efficient
  frontier was solved and plotted. This tiny synthetic comparison does not
  imply optimization beats the equal-weight baseline.
- No external cash flows are modeled because the transaction schema has no
  deposit/withdrawal event; returns are not cash-flow-adjusted TWR/MWR.
- Hourly and daily histories are rejected when combined. Missing data can be
  rejected or propagated; no interpolation is performed. Callers must supply
  annualization factors and freshness limits.

## Contracts and Blockers

### Data Contract

Implemented locally: Decimal portfolio arithmetic, positive latest prices,
missing-price rejection, currency-code checks, no implicit FX conversion,
and explicit provider timestamp/max-age validation. Portfolio valuation
rejects a quote currency that differs from either the ledger or requested
portfolio currency. `USDT` is not treated as USD.

Not complete: JSON request/response serialization, real TV2 data/freshness
integration, market-hours-aware stale policy, and durable portfolio/snapshot
schema behavior.

### API Contract

No TV1 API endpoints were implemented. Portfolio CRUD, transaction HTTP
handlers, PnL/performance API responses, auth/authorization, and API error
mapping remain outstanding. The repository has no current API framework and
the contract does not define request/response bodies or auth design. Choosing
those without agreement would invent a public contract; this scope remains
BLOCKED, not passed.

### Persistence Consistency

The DynamoDB transaction adapter uses the documented `portfolio_id` /
`transaction_id` keys, strongly consistent queries, pagination, and conditional
duplicate prevention. It was tested only with a fake table. Oversell checking
still follows query-then-write, so concurrent sells can race; no aggregate
holdings/version row is defined in the current Data Contract to make that
operation atomic. A schema/design decision and real integration test are
required.

## Security, Reproducibility, and Git

- Secret-pattern search found only `.env.example`, whose API-key fields are
  empty placeholders; no credential value was found in the inspected source,
  docs, tests, or evidence.
- `.venv/` and its Python executable are ignored by `.gitignore` and not in
  Git’s tracked/untracked inventory.
- No TV2 source files were changed. Provider integration is mock-only.
- No AWS resources were created or accessed; no deployment was attempted.
- Ubuntu is **NOT RUN**: WSL status exits 50 and there is no usable local
  Ubuntu runtime or Linux CI workflow. Historical Ubuntu evidence verifies
  Phase 0 only, not this implementation.
- `requirements.lock.txt` was regenerated from the tested environment and no
  longer contains the old local Linux/Conda file URL.
- `git diff --check` passes; all untracked files were checked separately.
- The review itself did not approve end-to-end completion. A later explicit
  handover request authorizes a preservation commit for the inspected TV1
  files only; it does not authorize AWS deployment or Phase 2.

## Reproducibility

Windows:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\generate_m1_final_evidence.py
```

Ubuntu must first provide Python 3.12 and a Linux virtual environment; the
same lock-file/test/evidence commands must then be run with that environment's
Python. This is a proposed reproduction procedure, **not evidence that Ubuntu
has been tested**.

## File Inventory

Tracked inventory (34 files; only the four below marked modified are changed):

```text
.env.example
.gitignore
README.md
backend/__init__.py
backend/alerts/__init__.py
backend/market_data/__init__.py
backend/portfolio/__init__.py
backend/shared/__init__.py
docs/architecture/.gitkeep
docs/contracts/.gitkeep
docs/contracts/API_CONTRACT.md
docs/contracts/DATA_CONTRACT.md
docs/design/.gitkeep
docs/evidence/.gitkeep
docs/evidence/P0_data_contract_test.txt
docs/evidence/P0_environment.txt
docs/reports/.gitkeep
docs/worklogs/.gitkeep
docs/worklogs/PHASE_00.md
frontend/alerts/.gitkeep
frontend/analytics/.gitkeep
frontend/portfolio/.gitkeep
frontend/shared/.gitkeep
infrastructure/.gitkeep
requirements.lock.txt
requirements.txt
scripts/.gitkeep
tests/alerts/.gitkeep
tests/fixtures/.gitkeep
tests/fixtures/latest_prices.json
tests/integration/.gitkeep
tests/market_data/.gitkeep
tests/portfolio/.gitkeep
tests/test_data_contract.py
```

Tracked files modified: `.gitignore`, `README.md`, `requirements.txt`, and
`requirements.lock.txt`.

All 38 untracked TV1 files (including each file in the evidence directory)
are enumerated by the final
[`git_status.txt`](../evidence/M1_FINAL/git_status.txt). They include the
portfolio source modules, analytics modules, TV1 tests, evidence generator,
Phase 1 reports and test/evidence artifacts.
No `.venv`, large market dataset, or cache is included.

## Final Decision

**NOT READY FOR END-TO-END RELEASE** as a complete TV1 delivery. Local algorithms and
synthetic evidence pass, but the API/auth contract is BLOCKED, DynamoDB
oversell consistency is not atomic, live TV2/AWS integration is NOT RUN, and
Ubuntu reproducibility is NOT VERIFIED. The separately authorized
TV1-only preservation commit records current progress; only the implementation
scope listed as PASS/PARTIAL above is claimed complete.
