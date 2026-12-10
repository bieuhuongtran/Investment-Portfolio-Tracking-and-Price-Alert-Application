# M1-01 Worklog

## Scope

Phase 1 portfolio management implementation on `feature/portfolio`.

## Design Decisions

- Weighted average cost is the baseline cost-basis method.
- Transaction ordering is `(executed_at, created_at, transaction_id)`.
- BUY fees increase cost basis.
- SELL fees reduce net sale proceeds.
- Short selling is prohibited.
- Currency conversion is not assumed.
- TV2 is accessed through an adapter interface rather than directly.

## Remaining

- Run API and persistence integration tests after an approved API/auth and
  durable-data design exists.
- Run real TV2 and AWS integration tests; current provider/repository tests
  use in-memory/fake implementations.
- Make concurrent oversell protection atomic after the Data Contract defines
  an aggregate/version representation.
- Verify on Ubuntu; the current evidence is Windows-only.
- Define a display rounding policy; repeating weighted-average precision is
  covered at the active Decimal context precision.
- Add HTTP/API handlers only after API framework conventions are confirmed.
- Review git diff before commit.

## Phase 1 Audit History

- Verified Windows `.venv` with Python 3.12.10; declared dependencies were
  already installed and `pip check` passed.
- The initial Phase 1 audit run had 36 passed; this is historical baseline
  evidence and is superseded by the full suite below.
- Financial smoke fixture and Decimal precision regression passed.
- Currency-mixing and malformed-timestamp defects found during audit were
  corrected and covered with regression tests.

## Phase 1 Continuation and Final Review

- Implemented currency-safe valuation, per-asset quote freshness validation,
  performance/risk/optimization analytics, a repository abstraction, and a
  DynamoDB transaction adapter. The provider and DynamoDB table remain
  mock-tested; no real TV2 or AWS integration occurred.
- Full Windows suite: 83 passed, 0 failed, 0 skipped; 76 portfolio
  unit/contract cases and 7 Data Contract cases. There are 0 real integration
  tests. Coverage run also passed all 83 tests; combined portfolio source
  statement/branch coverage was 83%.
- Reproducible, deterministic synthetic financial, performance, risk, and
  optimization outputs are in `docs/evidence/M1_FINAL/`; they are not
  real-market evidence.
- The TV1 API stage is blocked pending framework, payload, and auth decisions.
  DynamoDB oversell checks are not atomic under concurrent writes.
- Final acceptance report:
  `docs/reports/M1_03_FINAL_ACCEPTANCE.md`.
- No TV2 source changes, commit, push, AWS deployment, Phase 2, or Phase 3.
