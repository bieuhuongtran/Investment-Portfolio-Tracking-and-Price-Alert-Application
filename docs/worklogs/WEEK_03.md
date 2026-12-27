# Week 3 Worklog — TV2: Market Data & Alerts

## 1. Scope

TV2 responsibilities:
- Alert evaluation and threshold checking.
- Notification processing through AWS SNS.
- Scheduled invocation and AWS integration testing.
- Logging, monitoring, and evidence collection.

## 2. AlertEvaluator

- Updated `backend/alerts/alert_evaluator_runtime.py`.
- Updated `backend/alerts/alert_rules_repo.py`.
- Synchronized the updated source files into the Lambda deployment package.
- Rebuilt and deployed the `TV2-AlertEvaluator` Lambda package.
- Verified Lambda runtime: Python 3.13.
- Verified handler: `backend.alerts.alert_evaluator_lambda.lambda_handler`.
- Verified execution role: `LabRole`.
- Verified required environment variables:
  - `ALERT_RULES_TABLE=AlertRules`
  - `LATEST_PRICES_TABLE=LatestPrices`
  - `ALERT_HISTORY_TABLE=AlertHistory`

## 3. Alert Evaluation Test

- Invoked `TV2-AlertEvaluator` using the AWS Lambda test event `TV2AlertEvaluatorW3Test`.
- Lambda returned HTTP status code 200.
- CloudWatch Logs confirmed successful dependency initialization and evaluation.
- The observed evaluation returned `total=0` because the test alert had already reached the `TRIGGERED` state.

## 4. NotificationWorker and EventBridge Scheduler

- Verified `TV2-NotificationWorker` configuration:
  - Runtime: Python 3.13
  - Handler: `backend.alerts.notification_lambda.lambda_handler`
  - Execution role: `LabRole`
  - `ALERT_HISTORY_TABLE=AlertHistory`
  - `SNS_TOPIC_ARN` configured for `InvestmentPortfolioAlerts`.
- Created EventBridge Scheduler schedule:
  - Name: `TV2-NotificationWorker-1min`
  - Schedule: `rate(1 minute)`
  - Target: `TV2-NotificationWorker`
  - Status: Activated
  - Execution role: `LabRole`

## 5. End-to-End Alert Notification Test

Test alert:
- Alert ID: `alert-tv2-e2e-001`
- Asset: `crypto:BTC`
- Operator: `GTE`
- Threshold: `45000 USD`
- Observed price: `45740.5 USD`
- Alert type: `ONE_TIME`

Observed results:
- AlertEvaluator triggered the alert.
- An event was recorded in `AlertHistory` with initial status `PENDING`.
- NotificationWorker processed the pending event.
- CloudWatch Logs reported `total=1, sent=1, failed=0, skipped=0`.
- AlertHistory status changed to `SENT`.
- SNS notification email was received successfully.
- A subsequent scheduled invocation reported `total=0, sent=0, failed=0, skipped=0`.

This confirms the tested alert-to-email flow. Further concurrency and duplicate-delivery stress testing is not claimed here.

## 6. Automated Tests

- Ran the complete TV2 test suite:
  `python -m pytest tests/alerts tests/collector tests/market_data tests/storage -q`.
- Result: **307 passed**.
- All tested TV2 modules passed successfully.

## 7. CloudWatch Monitoring Dashboard

- Created the CloudWatch Dashboard `Market Data Alerts`.
- Configured monitoring widgets for the three TV2 Lambda functions:
  - `TV2-PriceCollector`: Duration and Errors.
  - `TV2-AlertEvaluator`: Invocations and Errors.
  - `TV2-NotificationWorker`: Duration, Invocations, and Errors.
- Configured the selected metric periods to 5 minutes.
- Reviewed dashboard metrics using the 1-day time range.
- Observed no Lambda errors in the displayed monitoring period.

## 8. Remaining Work
- Review and implement Infrastructure as Code (IaC) for TV2-managed AWS resources.
- Review remaining integration tests.
- Finalize Week 3 technical documentation and evidence references.
