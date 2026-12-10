# Phase 1 Technical Audit

## Scope and Environment

Audit of the TV1 portfolio implementation on `feature/portfolio`. The work
preserved the existing Phase 1 changes and did not edit TV2 modules.

- Windows
- Python 3.12.10 from `.venv\Scripts\python.exe`
- pytest 9.2.0
- Dependencies from `requirements.txt` installed/already satisfied in `.venv`
- `.venv/` is ignored by `.gitignore`

`requirements.lock.txt` contains a `packaging` dependency pinned to a local
Linux/Conda file URL. It was not used for Windows installation; the portable
`requirements.txt` was verified instead.

## Code Reviewed

- `backend/portfolio/models.py`
- `backend/portfolio/exceptions.py`
- `backend/portfolio/transactions.py`
- `backend/portfolio/cost_basis.py`
- `backend/portfolio/holdings.py`
- `backend/portfolio/pnl.py`
- `backend/portfolio/valuation.py`
- `backend/portfolio/repository.py`
- `backend/portfolio/service.py`
- `backend/portfolio/market_data.py`
- `tests/portfolio/test_portfolio_phase1.py`
- Phase 0 data contract, API contract, and Phase 1 reports/worklog

## Findings and Changes

1. **Mixed-currency history could corrupt cost basis.** Transactions for one
   asset were previously combined even when recorded in different currencies.
   The shared transaction-history validation now rejects the mismatch; the
   service checks a buy before storing it.
2. **Malformed timestamps leaked `AttributeError`.** Timestamp types,
   timezone awareness, and UTC offsets are now validated and invalid inputs
   raise the domain `ValidationError`.
3. **Financial calculators could silently combine unrelated records.**
   Histories with multiple portfolio IDs or duplicate transaction IDs are
   now rejected before sorting/calculation.
4. **Currency strings allowed non-letter characters.** Validation now
   requires 3- or 4-character uppercase ASCII alphabetic codes.
5. **Repeating weighted-average costs lacked a precision regression.** Added
   a test for 5/3 at the active Decimal precision of 28.

All findings above have regression coverage. No unrelated modules or TV2
sources were changed.

## Financial Formula Verification

- Buy cost basis: `quantity * unit_price + buy_fee`
- Average cost: `remaining_cost_basis / quantity`
- Disposed cost: `average_cost * sold_quantity`
- Net proceeds: `sold_quantity * sale_price - sell_fee`
- Realized PnL: `net_proceeds - disposed_cost`
- Market value: `quantity * latest_price`
- Unrealized PnL: `market_value - remaining_cost_basis`
- Unrealized PnL percentage: `unrealized_pnl / remaining_cost_basis * 100`

The executable synthetic fixture produced quantity `2`, remaining cost basis
`222`, average cost `111`, realized PnL `38`, market value `320`, unrealized
PnL `98`, and total PnL `136` (all USD). Its unrealized percentage was
`44.14414414414414414414414414`. The repeating average test produced
`1.666666666666666666666666667`. No float conversion or cent-level display
rounding is used.

## Verification Results

| Check | Result | Measured time |
|---|---:|---:|
| Full pytest suite | PASS — 36 passed, 0 failed, 0 skipped | 3.60 s wall; pytest 0.62 s |
| TV1 Phase 1 suite | PASS — 29 passed, 0 failed, 0 skipped | 3.74 s wall; pytest 0.52 s |
| Data Contract tests | PASS — 7 passed (included in full suite) | Included |
| Synthetic financial smoke | PASS | 0.94 s |
| `compileall backend tests` | PASS | 0.65 s |
| `pip install -r requirements.txt` | PASS — already satisfied | 7.29 s |
| `pip check` | PASS — no broken requirements | 1.74 s |
| `git diff --check` plus untracked-file check | PASS — 17 untracked files | 8.87 s |

Test output and command details are captured in
[`../evidence/M1_01_PHASE1_TEST_RESULTS.txt`](../evidence/M1_01_PHASE1_TEST_RESULTS.txt).

## PASS / FAIL / SKIPPED

- **PASS:** 36 automated tests; synthetic smoke; compile; dependency
  resolution; `.venv` ignore check; whitespace checks.
- **FAIL:** 0 automated tests failed.
- **SKIPPED:** 0 collected tests were skipped.
- **Not run / out of scope:** HTTP/API integration, persistent-storage
  integration, live market-data/TV2 adapter and freshness behavior, AWS
  integration/deployment, and Phase 2/3 tests. The relevant APIs/services
  are not implemented here or were explicitly excluded from the task. This
  audit does not claim end-to-end acceptance of those areas.

## Git and Delivery Boundary

- Branch confirmed: `feature/portfolio`, tracking `origin/feature/portfolio`.
- Existing untracked Phase 1 files were preserved.
- `.venv` remains ignored.
- `git diff --check` passed; because implementation files were untracked,
  all untracked files were additionally checked with `git diff --no-index
  --check`.
- No commit, push, AWS deployment, or TV2 change was made.
- Phase 2 and Phase 3 were not started.
