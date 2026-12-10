# M1-01 Portfolio Phase Acceptance Report

## Acceptance Basis

This report records the actual audit and test results for the TV1 Phase 1
implementation. No Phase 2 or Phase 3 work is included.

## Environment

- Operating system: Windows
- Python: 3.12.10
- Test framework: pytest 9.2.0
- Repository environment: `.venv`
- Conda: not required because no usable Conda executable was found
- Declared dependencies: `pip install -r requirements.txt` completed
  successfully; all packages were already satisfied in `.venv`.
- `pip check`: no broken requirements found.
- `.venv` is excluded by `.gitignore`.

## Test Results

- Full suite: 36 passed, 0 failed, 0 skipped
- Phase 1 suite: 29 passed, 0 failed, 0 skipped
- Data Contract suite: 7 passed, 0 failed
- Compile check: backend and tests compiled successfully
- Financial smoke fixture: passed
- Whitespace check: `git diff --check` passed; all 17 untracked
  files were separately checked with `git diff --no-index --check`.

## Actual Financial Results

The synthetic fixture produced:

- Remaining quantity: 2
- Remaining cost basis: 222 USD
- Average cost: 111 USD
- Realized PnL: 38 USD
- Market value: 320 USD
- Unrealized PnL: 98 USD
- Unrealized PnL percentage: 44.14414414414414414414414414 percent
- Total PnL: 136 USD

These values match the independent synthetic expected values.

## Audit Fixes

- Rejects mixed currencies for the same asset before portfolio history is
  calculated or a transaction is stored.
- Rejects mixed-portfolio histories and duplicate transaction IDs in financial
  calculations, avoiding accidental aggregation and overwritten PnL results.
- Invalid, naive, and non-UTC transaction timestamps now raise
  `ValidationError` instead of leaking an attribute error.
- Currency codes must contain only uppercase ASCII letters.
- Regression tests cover repeating weighted-average Decimal precision.

## Implementation Review

Implemented:

- Transaction validation
- Weighted average cost basis
- Holding and liquidation calculations
- Realized PnL
- Unrealized PnL
- Portfolio valuation
- Asset weights
- Decimal parsing and finite-value checks
- In-memory repository with duplicate transaction protection
- Oversell prevention
- Market-data provider interface

Not implemented or not verifiable in this Phase 1 local audit:

- No HTTP/API handlers were implemented.
- No DynamoDB or durable persistence was implemented.
- Latest-price timestamp freshness and stale-data policy are not represented
  by portfolio valuation.
- The contract only defines a Python adapter boundary, not a TV2 implementation.
- No explicit display or intermediate rounding policy beyond Python Decimal
  context precision is defined.

No live market data or AWS integration test was run. These gaps are not
represented as passed end-to-end acceptance.

## Boundary Checks

- Git branch: `feature/portfolio`
- TV2 modules: unchanged; no files outside TV1 portfolio, tests, and Phase 1
  audit documentation were edited
- TV2 branch: not checked out or edited
- AWS resources: none created
- Secrets: none found in audited implementation, tests, or reports
- Virtual environment: `.venv` is ignored by `.gitignore`
- Git commit: not created
- Git push: not performed

## Conclusion

The implemented local Phase 1 financial core passes its unit, smoke, and
regression tests on the actual Windows Python 3.12 environment. API and
durable storage are not complete, so this is not full end-to-end acceptance.
No Phase 2 or Phase 3 implementation was performed.
