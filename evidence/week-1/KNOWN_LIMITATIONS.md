# Known Limitations

## Completed and locally verified

- Transaction validation, ledger-based holdings, weighted average cost,
  realized/unrealized P&L and valuation calculations.
- Portfolio CRUD and cash/holdings accounting at the service/repository layer.
- Portfolio deletion is restricted to portfolios with no transaction history;
  public API deletion and history-retention semantics still need agreement.
- A DynamoDB account repository that uses `TransactWriteItems` to update the
  portfolio aggregate and put the ledger row together. The portfolio version
  and transaction key are conditional guards; local fake-client tests verify
  request construction and conflict classification.
- Performance, risk, and long-only optimization functions on caller-supplied
  time-series or covariance data.
- Snapshot capture, duplicate timestamp protection, ordered history, derived
  performance metrics, and a DynamoDB snapshot adapter.
- DynamoDB transaction ledger rows with duplicate-ID conditional writes and
  paginated strongly consistent reads.
- Windows Python 3.12.10 run: 97 tests passed, compilation passed, and pinned
  dependency consistency passed.

## Implemented initially, with further work needed

- DynamoDB repositories have only fake-client/table unit tests. The account
  aggregate attributes (`name`, `currency`, `cash_balance`, `holdings`,
  `version`) need schema/migration agreement before use with a deployed table;
  behavior has not been tested against DynamoDB Local or AWS.
- The older `DynamoDBTransactionRepository` is a transaction-only adapter and
  does not atomically update a portfolio. Trade writes must use
  `DynamoDBPortfolioAccountRepository` for the versioned path.
- Market-price access is a protocol boundary with freshness validation; there
  is no connected TV2 provider or market-hours policy.
- Portfolio snapshots capture held assets and market value. Cash, external
  deposits/withdrawals, FX, and a scheduled snapshot process are not modeled.
- The efficient-frontier plot uses a noninteractive Agg canvas; plot
  generation is covered by a local file-output test.

## Not integrated or not implemented

- API Gateway route and authorizer deployment/configuration and live HTTP
  verification. The local proxy handler and TV1 request mapping are implemented.
- Live AWS validation of atomic writes, version conflicts, and DynamoDB
  oversell prevention. In-memory concurrency tests and fake clients are not
  evidence of AWS concurrency behavior.
- The TV2 market data collector, price alerts, SNS notifications, and a live
  LatestPrices integration. Fetched TV2 refs contain no implementation commit.
- AWS infrastructure, deployment, live AWS tests, or cost/monitoring setup.
- Ubuntu execution for this implementation.

## Week 2 work

1. Configure/deploy API Gateway routes and authorizer for the local handler;
   verify the integration without claiming deployment before it occurs.
2. Agree and migrate the portfolio aggregate schema, transaction idempotency,
   and version behavior; validate atomic writes in an approved DynamoDB test
   environment.
3. Agree snapshot cadence, cash-flow semantics, and TV2 freshness behavior;
   add approved integration tests.
4. Run the pinned setup on Ubuntu and add CI coverage.
5. Complete infrastructure and security review before any deployment.
