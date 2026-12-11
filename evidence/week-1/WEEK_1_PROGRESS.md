# Week 1 Progress

## Project and branch

- Project: Investment Portfolio Tracking and Price Alert Application.
- Audited branch: `feature/portfolio`.
- Remote HEAD at audit start: `b332d679afcc2b28e7aabe76cf7c90e1e0ce921a`
  (`feat(portfolio): preserve TV1 implementation and technical handover`,
  2026-12-10 18:51:18 +07:00).
- Deadline stated in the project task: 2026-12-12. The task did not specify the
  exact start of the Week 1 window, so compliance with its start boundary cannot
  be conclusively verified from repository history alone.

## Work completed and observed outcome

- Fetched remote refs and fast-forwarded the local branch to the existing
  remote TV1 handover commit without resetting or deleting branches.
- Installed the full pinned dependency set into the ignored local `.venv`.
- Fixed headless efficient-frontier chart generation to use an Agg canvas; the
  existing chart test now passes without a local Tcl/Tk installation.
- Added TV1 portfolio snapshot capture, immutable in-memory and DynamoDB
  snapshot repositories, ordered snapshot reads, and derived history metrics.
- Added four snapshot regression tests covering valuation, missing-price and
  UTC validation, duplicate timestamps, paginated DynamoDB reads, and metrics.
- Added portfolio CRUD and cash/holdings aggregates, thread-safe in-memory
  trade application, and a DynamoDB `TransactWriteItems` repository with
  version and duplicate-ID guards. Tests cover account CRUD, cash/cost basis,
  oversells, local concurrent sells, transaction construction, and cancellation
  classification. Real AWS concurrency behavior remains unverified.
- Updated project and handover documentation and added this traceability and
  audit package.
- Final local verification: **93 passed, 0 failed**; `compileall` exit 0;
  `pip check` reports no broken requirements.
- TV1 implementation commit: `3a3682b805dde4730f3debb5cb43fa7d90244e91`,
  authored by `bieuhuongtran` at 2026-12-11 16:56:19 +07:00. The evidence
  delivery commit follows it on the same branch.
- Account/atomic-write commit: `706053609c9162c931e0088b39c9d4096a6f6e2d`,
  authored by `bieuhuongtran` at 2026-12-11 17:12:19 +07:00. The evidence
  delivery update follows it on the same branch.
- Follow-up on 2026-12-11 implements the API Gateway proxy adapter, authorizer-
  based ownership, request validation, JSON serialization, and HTTP error
  mapping in `backend/portfolio/api.py`. Three API regression tests bring the
  local suite to 96 passing tests. This is local handler code, not an AWS
  deployment or live API Gateway test.
- Local and Git history inspection found an alternate API module in the stash.
  It depended on incompatible model/service classes and had no owner check, so
  it was not restored verbatim; the compatible handler was implemented on the
  current service and repository interfaces.

## Member assignment and Git attribution

- TV1 assignment: Trần Biểu Hương (24110088), portfolio and analytics.
- TV2 assignment: Ngô Trần Ngân Đô (24110234), market data and alerts.
- The current remote `feature/market-alert` branch contains only the shared
  foundation commit. No TV2 implementation commit was found in fetched refs;
  this does not establish whether TV2 has unpushed local work elsewhere.
- Git authors and timestamps are recorded in `GIT_HISTORY.txt`. Assignment
  records above do not substitute for commit attribution.

## Work remaining

- API handler implementation is local. API Gateway routes and authorizer still
  need deployment wiring and verification.
- The new DynamoDB account repository writes the aggregate and ledger
  atomically with a version guard, but its schema migration and AWS behavior
  remain unverified. The older transaction-only adapter is not safe for trade
  writes.
- Snapshot cadence, cash-flow treatment, and market-hours price freshness need
  agreement. Current snapshots value holdings only and are not cash-flow
  adjusted.
- Live AWS/TV2 integration, AWS deployment, and Ubuntu verification remain
  unperformed.

The 2026-12-10 commit `b332d679afcc2b28e7aabe76cf7c90e1e0ce921a` predates the
2026-12-11 snapshot, CRUD/atomic repository, evidence, and API follow-up commits.
See `GIT_HISTORY.txt` for timestamps and file-level history. See
`REQUIREMENTS_TRACEABILITY.md`, `TECHNICAL_AUDIT.md`, and
`KNOWN_LIMITATIONS.md` for the evidence behind these statements.
