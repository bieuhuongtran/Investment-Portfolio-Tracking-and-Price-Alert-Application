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
- Updated project and handover documentation and added this traceability and
  audit package.
- Final local verification: **87 passed, 0 failed**; `compileall` exit 0;
  `pip check` reports no broken requirements.
- TV1 implementation commit: `3a3682b805dde4730f3debb5cb43fa7d90244e91`,
  authored by `bieuhuongtran` at 2026-12-11 16:56:19 +07:00. The evidence
  delivery commit follows it on the same branch.

## Member assignment and Git attribution

- TV1 assignment: Trần Biểu Hương (24110088), portfolio and analytics.
- TV2 assignment: Ngô Trần Ngân Đô (24110234), market data and alerts.
- The current remote `feature/market-alert` branch contains only the shared
  foundation commit. No TV2 implementation commit was found in fetched refs;
  this does not establish whether TV2 has unpushed local work elsewhere.
- Git authors and timestamps are recorded in `GIT_HISTORY.txt`. Assignment
  records above do not substitute for commit attribution.

## Work remaining

- Portfolio CRUD and TV1 HTTP handlers remain unimplemented.
- API payload/error/authentication details require a shared contract decision.
- DynamoDB trade writes do not atomically update a portfolio aggregate and the
  ledger; optimistic version protection and concurrent oversell prevention
  remain incomplete.
- Snapshot cadence, cash-flow treatment, and market-hours price freshness need
  agreement. Current snapshots value holdings only and are not cash-flow
  adjusted.
- Live AWS/TV2 integration, AWS deployment, and Ubuntu verification remain
  unperformed.

See `REQUIREMENTS_TRACEABILITY.md`, `TECHNICAL_AUDIT.md`, and
`KNOWN_LIMITATIONS.md` for the evidence behind these statements.
