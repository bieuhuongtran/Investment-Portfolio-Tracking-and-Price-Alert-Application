# Known Limitations

## Completed and locally verified

- Transaction validation, ledger-based holdings, weighted average cost,
  realized/unrealized P&L and valuation calculations.
- Performance, risk, and long-only optimization functions on caller-supplied
  time-series or covariance data.
- Snapshot capture, duplicate timestamp protection, ordered history, derived
  performance metrics, and a DynamoDB snapshot adapter.
- DynamoDB transaction ledger rows with duplicate-ID conditional writes and
  paginated strongly consistent reads.
- Windows Python 3.12.10 run: 87 tests passed, compilation passed, and pinned
  dependency consistency passed.

## Initially implemented, with further work needed

- DynamoDB repositories have only fake-table unit tests. Their behavior has
  not been tested against DynamoDB Local or AWS.
- Market-price access is a protocol boundary with freshness validation; there
  is no connected TV2 provider or market-hours policy.
- Portfolio snapshots capture held assets and market value. Cash, external
  deposits/withdrawals, FX, and a scheduled snapshot process are not modeled.
- The efficient-frontier plot uses a noninteractive Agg canvas; plot
  generation is covered by a local file-output test.

## Not integrated or not implemented

- Portfolio CRUD, an API Gateway/Lambda handler, API authorization, and
  agreed request/response schemas.
- Atomic `TransactWriteItems` updates spanning a portfolio aggregate and
  transaction ledger, version guards, and concurrency-safe DynamoDB oversell
  prevention. Current in-memory behavior is not evidence of AWS concurrency.
- The TV2 market data collector, price alerts, SNS notifications, and a live
  LatestPrices integration. Fetched TV2 refs contain no implementation commit.
- AWS infrastructure, deployment, live AWS tests, or cost/monitoring setup.
- Ubuntu execution for this implementation.

## Week 2 work

1. Agree API schemas and authorization with the team before implementing
   CRUD/handlers.
2. Agree the portfolio aggregate schema, transaction idempotency, and version
   behavior, then implement atomic writes and concurrency tests.
3. Agree snapshot cadence, cash-flow semantics, and TV2 freshness behavior;
   add approved integration tests.
4. Run the pinned setup on Ubuntu and add CI coverage.
5. Complete infrastructure and security review before any deployment.
