# Investment Portfolio Tracking and Price Alert Application

## Project Information

- Course: Cloud Computing
- Group: Domain Apps
- Semester: HK1 2026-2027
- Supervisor: Huynh Xuan Phung
- Platform: AWS Learner Lab

## Objective

Develop a serverless application for tracking
stock and cryptocurrency portfolios, calculating
profit and loss, storing historical market data,
and sending conditional price alerts.

No real trading is performed.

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

## Member 1 - Portfolio and Analytics

- Portfolio management
- Simulated BUY and SELL transactions
- Weighted average cost basis
- Realized and unrealized P&L
- Portfolio snapshots
- Performance dashboard

## Member 2 - Market Data and Alerts

- Market data provider integration
- Price collection and normalization
- EventBridge scheduling
- DynamoDB and S3 storage
- Alert rule management
- SNS email notifications
- CloudWatch monitoring
- Error recovery

## AWS Constraints

- Regions: us-east-1 or us-west-2
- Use existing LabRole
- No new IAM users or roles
- Private S3 storage
- Project and Owner resource tags
- No credentials committed to Git
- Cost monitoring and resource cleanup

## Documentation

- docs/contracts/DATA_CONTRACT.md
- docs/contracts/API_CONTRACT.md
- docs/worklogs/
- docs/evidence/

## Local Environment

- Ubuntu 26.04 LTS
- Python 3.12
- Node.js 22
- AWS CLI v2

## Testing

On Windows, run from the repository root:

    .venv\Scripts\python.exe -m pytest -q

On Ubuntu, create a Python 3.12 virtual environment, install the pinned
dependencies, then run:

    python3 -m pip install -r requirements.lock.txt
    python3 -m pytest -q

## Project Status

TV1 financial calculations, performance metrics, risk metrics, portfolio
optimization routines, and a DynamoDB transaction repository adapter are
implemented with synthetic/unit test evidence. The DynamoDB adapter has not
been tested against AWS.

The TV1 HTTP API, portfolio CRUD/persistence integration, authentication
design, concurrency-safe oversell prevention, and real TV2 market-data
integration remain incomplete or blocked. Freshness limits must be supplied
per asset; market-hours policy is not implemented. Full Ubuntu execution and
AWS deployment have not been performed. Synthetic evidence is not live-market
performance evidence.

## Future Development

- Complete TV1 API and end-to-end persistence integration.
- Agree API request/response and authentication contracts.
- Resolve atomic portfolio/transaction consistency for concurrent writes.
- Verify the complete suite on Ubuntu.
- Deploy only after explicit approval and cloud-readiness review.
- Research: Price Volatility Forecasting
