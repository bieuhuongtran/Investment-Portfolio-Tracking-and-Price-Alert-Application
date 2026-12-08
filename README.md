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

Run:

    python -m pytest tests/test_data_contract.py -v

## Project Status

Phase 0 - Project Foundation.

Application implementation and AWS deployment are pending.

## Future Development

- Phase 1: Portfolio Tracking and Price Alerts
- Phase 2: Portfolio Risk Analysis
- Phase 3: Markowitz Portfolio Optimization
- Research: Price Volatility Forecasting
