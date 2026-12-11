# Investment Portfolio Tracking and Price Alert Application

## Project Information

- Course: Cloud Computing
- Group: Domain Apps
- Semester: HK1 2026-2027
- Supervisor: Huynh Xuan Phung
- Platform: AWS Learner Lab

## Objective

Build a serverless application for tracking stock and cryptocurrency
portfolios, calculating profit and loss, storing historical market data, and
sending conditional price alerts. No real trading is performed.

## System Architecture

```mermaid
flowchart TD
    User[Web Dashboard] --> API[API Gateway]
    API --> Portfolio[Portfolio Lambda]
    API --> AlertAPI[Alert API Lambda]
    Portfolio --> DB1[(Portfolio DynamoDB)]
    Portfolio --> Prices[(LatestPrices)]
    Schedule[EventBridge] --> Collector[Collector Lambda]
    Collector --> Market[External Market API]
    Market --> Collector
    Collector --> Prices
    Collector --> S3[(S3 Price History)]
    Collector --> Engine[Alert Evaluator]
    AlertAPI --> Rules[(AlertRules)]
    Engine --> Rules
    Engine --> History[(AlertHistory)]
    Engine --> SNS[Amazon SNS]
    SNS --> Email[Email Notification]
```

## Team Ownership

- **TV1 — Trần Biểu Hương (24110088):** portfolio transaction ledger,
  cost-basis accounting, valuation and analytics.
- **TV2 — Ngô Trần Ngân Đô (24110234):** market data and price alerts. The
  `feature/market-alert` branch currently contains only the shared foundation
  commit; no TV2 implementation commit was found in the fetched history.

TV2 owns `LatestPrices`, alert rules, collection, and notifications. TV1 reads
market prices only through an adapter boundary. TV1 changes on this branch do
not modify `backend/market_data/` or `backend/alerts/`.

## Repository Structure

```text
backend/portfolio/    TV1 portfolio CRUD/API, ledger, snapshots and analytics
backend/market_data/  TV2-owned market-data module
backend/alerts/       TV2-owned price-alert module
tests/portfolio/      TV1 unit and contract tests
tests/fixtures/       Shared contract fixtures
docs/contracts/       Shared TV1/TV2 data and API contracts
docs/reports/         Technical and acceptance reviews
evidence/week-1/      Week 1 report and verification artifacts
```

## Week 1 Implementation Status

TV1 has implemented portfolio CRUD at the service/repository layer, validated
BUY/SELL transactions, an in-memory account ledger, and a DynamoDB account
repository that atomically writes the portfolio aggregate and transaction row
with a version guard. Weighted average cost, realized and unrealized P&L,
valuation, price freshness checks, performance and risk analytics, long-only
Markowitz optimization, and portfolio snapshots with history-based metrics
are also implemented. Financial calculations use `Decimal`; statistical
analytics use synthetic test fixtures.

The versioned DynamoDB account schema is implemented and mock-tested, but its
additional `name`, `currency`, `cash_balance`, `holdings`, and `version`
attributes need deployment/migration agreement before use with a real table.
The older transaction-only adapter remains available for ledger reads and
does not provide aggregate atomicity; production trade writes must use
`DynamoDBPortfolioAccountRepository`. A local API Gateway proxy handler is
implemented in `backend/portfolio/api.py`; it takes the authenticated owner
from API Gateway authorizer context and validates request/response data.
Configure and verify deployed routes and authorizer separately. Snapshot
valuation covers held assets only; cash flows are not modeled. No live AWS or
TV2 integration has been run.

## AWS Constraints

- Regions: `us-east-1` or `us-west-2`.
- Use the existing Learner Lab role; do not create IAM users or roles.
- Keep S3 private, tag resources, commit no credentials, monitor cost and
  clean up resources.
- No AWS deployment or live AWS integration test is claimed by this branch.

## Local Environment and Setup

The audited environment uses Windows and Python 3.12.10. Python 3.12 is the
supported local version. From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip check
```

Ubuntu reproduction commands are:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pip check
```

Ubuntu is not yet verified for this implementation.

## Testing and Reproduction

Run the full test suite and Python compilation checks from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m compileall -q backend tests scripts
```

The current Windows run completed **97 tests passed, 0 failed**, and
`compileall` and `pip check` passed. Re-run the commands to reproduce; saved
outputs are in `evidence/week-1/`. The tests use local fakes and synthetic
data. They do not represent AWS integration or empirical market performance.

## Evidence and Technical Reports

- [Week 1 evidence guide](evidence/week-1/README.md)
- [Requirements traceability](evidence/week-1/REQUIREMENTS_TRACEABILITY.md)
- [Week 1 progress](evidence/week-1/WEEK_1_PROGRESS.md)
- [Technical audit](evidence/week-1/TECHNICAL_AUDIT.md)
- [TV1 handover](docs/HANDOVER_TV1.md)
- [TV1 technical audit](docs/reports/TV1_TECHNICAL_AUDIT.md)
- [Shared data contract](docs/contracts/DATA_CONTRACT.md)
- [Shared API contract](docs/contracts/API_CONTRACT.md)

## Integration status

- Verify configured API Gateway routes and authorizer when wiring the Lambda.
- Agree/migrate the TV1 aggregate attributes and verify atomic behavior with
  DynamoDB Local or an approved AWS test table.
- Agree snapshot cadence, cash-flow treatment, and market-price freshness
  with TV2, then connect the LatestPrices adapter.
- Run the pinned environment on Ubuntu and add integration/CI coverage.
- Deploy only after infrastructure and cloud-readiness review.

No real trading, foreign-exchange conversion, deposits/withdrawals, AWS
deployment, or TV2 alert functionality is claimed as complete.
