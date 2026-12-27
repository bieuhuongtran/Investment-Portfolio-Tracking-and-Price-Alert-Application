# Week 4 Worklog — TV2: Market Data & Alerts

## 1. Scope

TV2 responsibilities:
- Automated alert evaluation through AWS EventBridge Scheduler.
- Alert rule state transition and threshold evaluation.
- Notification processing through AWS SNS.
- End-to-end AWS integration testing.
- CloudWatch monitoring and evidence collection.

## 2. AlertEvaluator Automation

- Created the EventBridge Scheduler schedule:
  - Name: `TV2-AlertEvaluator-1min`
  - Schedule group: `default`
  - Schedule expression: `rate(1 minute)`
  - Time zone: `Asia/Bangkok`
  - Target: `TV2-AlertEvaluator:$LATEST`
  - Target API: `Invoke`
  - Execution role: `LabRole`
  - Payload: `{}`
  - Status: Activated.
- Verified the schedule configuration in AWS Console.
- Verified automatic Lambda invocations through CloudWatch Logs.
- Observed consecutive executions approximately 60 seconds apart.

## 3. Automated Alert Evaluation Test

Test alert:
- Alert ID: `alert-tv2-week4-auto-001`
- Asset: `crypto:BTC`
- Operator: `GTE`
- Threshold: `49000 USD`
- Alert type: `ONE_TIME`

Observed results:
- AlertEvaluator processed the active alert rule.
- The observed BTC price was `49911.9 USD`.
- The rule condition was satisfied.
- AlertRules was updated:
  - `condition_met=true`
  - `status=TRIGGERED`
  - `version=2`
  - `last_triggered_at=2026-12-27T16:26:28.941833+00:00`

## 4. AlertHistory and Notification Processing

- Verified the corresponding AlertHistory record:
  - Alert ID: `alert-tv2-week4-auto-001`
  - Event ID: `d450b908-c5d7-49d3-bd78-59f95379c517`
  - Asset: `crypto:BTC`
  - Operator: `GTE`
  - Price: `49911.9 USD`
  - Threshold: `49000 USD`
  - Attempts: `1`
  - Notification status: `SENT`
- Verified that the notification event was recorded successfully.
- Confirmed that the corresponding SNS email was received.

## 5. CloudWatch Scheduler Invocation Verification

- Inspected CloudWatch Logs for `/aws/lambda/TV2-AlertEvaluator`.
- Observed scheduled executions at:
  - `2026-12-27T17:48:29.022Z`
  - `2026-12-27T17:49:29.041Z`
  - `2026-12-27T17:50:29.067Z`
- The executions were approximately 60 seconds apart.
- The observed evaluation results were:
  `total=0, successful=0, failed=0, triggered=0, skipped=0`.
- These invocations confirmed that EventBridge Scheduler automatically invoked the Lambda at one-minute intervals.
- Since the ONE_TIME test alert had already transitioned to `TRIGGERED`, no active rules remained during these observed executions.
- Therefore, these logs demonstrate scheduled invocation, while the alert-processing result is verified separately through AlertRules and AlertHistory.

## 6. End-to-End SNS Email Test

- Confirmed receipt of the email:
  - Subject: `Price Alert: BTC`
  - Sender: AWS Notifications
- Verified that the email payload contained:
  - Alert ID: `alert-tv2-week4-auto-001`
  - Event ID: `d450b908-c5d7-49d3-bd78-59f95379c517`
  - Asset: `crypto:BTC`
  - Price: `49911.9 USD`
  - Threshold: `49000 USD`
  - Operator: `GTE`

This confirms one successful automated alert-to-email test using the Week 4 test alert.

## 7. Evidence Collection

Evidence is stored under `docs/evidence/week4/`.

- Scheduler configuration:
  - `scheduler-enabled.png`
  - `scheduler_configuration_1.png`
  - `scheduler_configuration_2.png`
- Scheduler automatic invocation:
  - `scheduler-invocation-logs_1.png`
  - `scheduler-invocation-logs_2.png`
- AlertRules:
  - `alert_rule_1.png`
  - `alert_rule_2.png`
- AlertHistory:
  - `alert_history_1.png`
  - `alert_history_2.png`
- SNS email:
  - `sns_email.png`

## 8. Remaining Work

- Perform additional failure-scenario testing.
- Evaluate notification retry behavior and duplicate-delivery prevention.
- Review alert cooldown and repeated evaluation behavior.
- Complete full-system integration and stability testing.
- Review AWS resource usage and project cost.
- Review and implement Infrastructure as Code (IaC) for TV2-managed resources, if required.
- Finalize technical documentation, worklog, and demo video.
- Correlate actual work durations with commit timestamps and record verified working hours.

## 9. Work Duration

- Working period: 2026-12-27 to 2026-12-28.
- Estimated working time: Approximately 2.5 hours.
- Basis: Continuous working session, task progression, conversation history, and AWS evidence timestamps.
- Note: Multiple project tasks were handled concurrently during this session. The duration is an estimate, not a timer-measured value.
