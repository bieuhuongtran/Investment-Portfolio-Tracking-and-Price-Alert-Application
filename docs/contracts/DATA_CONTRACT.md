# Shared Data Contract v2.0

This document records the shared TV1/TV2 schemas and separates the existing
LatestPrices contract from Alert Engine proposals and implementation notes.
TV1 portfolio schemas and the LatestPrices shape below must not be changed
without agreement from both members.

Implementation status is tracked in the "Implementation status" section below.
Items not yet confirmed by both members are listed under "Open decisions".
## Ownership and DynamoDB inventory

| Table | Existing/proposed key | Data owner | Access |
|---|---|---|---|
| Portfolios | Existing: PK `portfolio_id` (String), no SK | TV1 | TV1 read/write; TV2 read-only through approved adapter |
| Transactions | Existing: PK `portfolio_id`, SK `transaction_id` (Strings) | TV1 | TV1 read/write; TV2 no access required |
| PortfolioSnapshots | Existing: PK `portfolio_id`, SK `timestamp` (UTC ISO-8601 String) | TV1 | TV1 read/write; TV2 no access required |
| LatestPrices | Existing baseline: PK `asset_id` (String), no SK | TV2 | TV2 write; TV1 and TV2 Alert Engine read |
| AlertRules | Implemented: PK `alert_id` (String), no SK | TV2 | TV2 engine read-write; TV2 evidence records deployment |
| AlertHistory | Implemented: PK `alert_id` (String), SK `event_id` (String) | TV2 | TV2 engine append/update; TV2 evidence records deployment |

Existing means supported by source, tests, or current shared contract. TV2's
published Week 2/3 evidence records a deployed `LatestPrices` table; the AWS
artifacts are retained under `docs/evidence/week2/` and
`docs/evidence/week3/`. This local integration run used mocks and did not
re-query the live table or verify caller permissions. No key/schema change is
authorized by this document.

## Shared scalar, time, and identifier rules

- Asset IDs are canonical, case-sensitive `stock:<SYMBOL>` or
  `crypto:<SYMBOL>` strings (examples `stock:AAPL`, `crypto:BTC`). `symbol` is
  uppercase; `asset_type` is lowercase `stock` or `crypto`. Build the ID from
  the provider-normalized type and symbol; never identify an asset by symbol
  alone. Reject whitespace, empty parts, unsupported asset types, and an
  `asset_id` inconsistent with the normalized pair. Provider alias mapping is
  an explicit market-data responsibility.
- `owner_id`, `portfolio_id`, `alert_id`, `event_id`, `source`, and currency
  are non-empty strings after trimming. IDs are opaque; do not infer ownership
  from their contents.
- Money and price values are finite positive DynamoDB Numbers represented as
  Python `Decimal`; JSON APIs represent them as decimal strings. Do not pass
  binary floats into financial comparisons. Reject NaN and infinities.
- Currency is an uppercase ISO-4217 code where supported (for current code,
  three uppercase letters); values must match the quote currency and, for
  portfolio-scoped alerts, the portfolio currency. There is no FX conversion.
- Persist and compare timestamps as UTC ISO-8601 RFC 3339 strings ending in
  `Z` (fractional seconds permitted), or as epoch seconds only where an index
  explicitly requires a numeric value. Do not mix formats in one key/index.
  `created_at`, `updated_at`, `timestamp`, and `fetched_at` are UTC.
- `LatestPrices.price > 0`; absence is not zero. A delayed, stale, future, or
  malformed quote cannot trigger an alert. TV2 currently uses 900 seconds for
  stocks and 300 seconds for crypto. TV1 receives age limits from deployment
  configuration and must be configured to match. TV1 uses `fetched_at` for
  table-record freshness; the Alert Engine checks `timestamp` for market-data
  age and `fetched_at` for record age. Stock alert eligibility also checks
  market-open status.

## Existing schemas (compatibility baseline)

### Portfolios (TV1)

The table key is `portfolio_id` (String). Week-1 source writes the aggregate
attributes `name` (String), `currency` (String), `cash_balance` (Number),
`holdings` (Map keyed by canonical asset ID, with Decimal `quantity`,
`remaining_cost_basis`, `average_cost`, and String `currency`), `version`
(integer Number), and optional `owner_id` (String). The account model and
repository are in `backend/portfolio/models.py` and
`backend/portfolio/accounts.py`. The older transaction-only path may represent
earlier records differently; use the TV1 account repository/adapter for
current portfolio state. `owner_id` is optional in the model for legacy/local
records, but an authenticated alert operation MUST fail closed if it is absent
or does not match the authenticated principal. Do not add alert-specific
attributes to Portfolios.

TV1's proposed deployment template adds derived `owner_portfolio_sort` for an
`OwnerPortfoliosIndex` (PK `owner_id`, SK `owner_portfolio_sort`) so API list
operations can Query by authenticated owner without Scan. This index is not
verified as deployed and requires migration review for an existing table.
`transaction_count` is an additive TV1 repository attribute used to prevent
deleting portfolio history while allowing a renamed empty portfolio to be
deleted. See `PORTFOLIO_DYNAMODB.md` for access patterns and rollback notes.

### LatestPrices (TV2 write / shared read)
Existing contract fixture shape, keyed by `asset_id`:

| Attribute | DynamoDB / JSON type | Requirement |
|---|---|---|
| `asset_id` | String | Required; partition key; canonical asset ID |
| `symbol` | String | Required; normalized uppercase symbol |
| `asset_type` | String enum | Required: `stock` or `crypto` |
| `price` | Number / decimal string | Required; finite and positive |
| `currency` | String | Required; currently fixtures use `USD` |
| `timestamp` | UTC ISO-8601 String | Required; quote/event time |
| `fetched_at` | UTC ISO-8601 String | Required; collector fetch time |
| `source` | String | Required; provider/fixture identity |

`tests/fixtures/latest_prices.json` and `tests/test_data_contract.py` validate
the fixture shape and basic values. Do not change this schema or its key in
this work. TV2 collector owns writes and must avoid replacing a newer quote
with an older one. `timestamp` is the provider quote time; `fetched_at` is set
after a successful provider request. When the quote timestamp and all quote
fields are unchanged, a conditional update may advance only `fetched_at`, and
only to a later successful fetch time. A same-timestamp quote with changed
price or provider metadata is a conflict and must not silently replace the
existing quote. Older quotes and cached responses with a non-newer `fetched_at`
must not refresh the record. TV1's `LatestPriceProvider` consumes normalized
IDs and requires an explicit freshness limit; no live adapter is present.

## Proposed schema: AlertRules (TV2)

### Keys and access patterns

Base key: PK `alert_id` (String), no sort key. This preserves the current
shared table-key declaration and supports direct item lookup/update/delete.
Alert creation must generate a globally unique opaque ID (UUID recommended).

Proposed GSI `OwnerUpdatedIndex`: PK `owner_id` (String), SK
`updated_at_alert_id` (String, `<UTC ISO timestamp>#<alert_id>`). Project
`portfolio_id`, `asset_id`, `alert_type`, `operator`, `threshold`, `currency`,
`enabled`, and `status` as needed. This supports owner-scoped `GET /alerts`
without Scan; filtering one portfolio is a `FilterExpression` on the owner's
query and may read other owner items. If per-portfolio query volume warrants
it, add a second `OwnerPortfolioUpdatedIndex` with PK
`owner_portfolio_key` (`<owner_id>#<portfolio_id>`), SK `updated_at_alert_id`.
GSI creation is a proposed infrastructure change and must be confirmed by TV2
before deployment. API identity always comes from the authorizer, never the
query string.

### Attributes and validation

| Field | Type | Req. | Rule |
|---|---|---:|---|
| `alert_id` | String | yes | PK; non-empty unique opaque ID |
| `owner_id` | String | yes | Authenticated principal; clients cannot choose it |
| `portfolio_id` | String or null | no | When set, portfolio-scoped; validate ownership before create/evaluate |
| `asset_id` | String | yes | Canonical identifier, derived/validated against asset_type + symbol |
| `asset_symbol` | String | yes | Uppercase normalized symbol; compatibility name for canonical symbol |
| `asset_type` | String enum | yes | `stock` or `crypto`; needed to construct/validate asset_id |
| `alert_type` | String enum | yes | Proposed `ONE_TIME` or `REPEATING` |
| `operator` | String enum | yes | `GT`, `GTE`, `LT`, or `LTE` |
| `threshold` | Number / decimal string | yes | Finite and > 0; compare in quote currency |
| `currency` | String | yes | Uppercase supported currency; must equal quote currency |
| `enabled` | Boolean | yes | API/user pause switch; disabled rules never evaluate/send |
| `status` | String enum | yes | `ACTIVE`, `TRIGGERED`, `DISABLED`, `ERROR`, or `DELETED` (soft-delete tombstone if retained) |
| `cooldown_seconds` | integer Number | no | Non-negative; default 0 for one-time, proposed default 3600 for repeating |
| `last_triggered_at` | UTC ISO string or absent | no | Last accepted trigger event, not attempted evaluation |
| `created_at` | UTC ISO string | yes | Set by service, immutable |
| `updated_at` | UTC ISO string | yes | Set by service on every accepted mutation |
| `owner_portfolio_key` | String | conditional | Required derived GSI key when portfolio_id exists |
| `version` | integer Number | recommended | Optimistic concurrency version; increment on mutation |
| `last_evaluated_at` | UTC ISO string | no | Operational cursor/diagnostic only; not a trigger guard |
| `condition_met` | Boolean | yes for evaluator | Persisted result of the last evaluation; used to detect the false-to-true edge. Updated atomically with the event and rule state |

`portfolio_id` absent means an asset-scoped alert; `owner_id` remains required.
To avoid inconsistent user terminology, `asset_symbol` is the API/documented
field, while persisted `asset_id` is the authoritative join key. Both must
agree. Reject unsupported operators/enums, zero/negative/non-finite thresholds,
invalid dates/currency, mismatched asset identifiers, unknown fields, and
updates that let a client change `owner_id`, `alert_id`, or timestamps.

Recommended state invariant: `enabled=false` => `status=DISABLED`; enabling a
rule sets `ACTIVE` unless it is a one-time rule already `TRIGGERED` (that rule
must remain terminal unless explicitly reset by an approved user operation).
`status=DELETED` is a tombstone and cannot evaluate. `ERROR` is reserved for a
permanent rule/configuration problem; transient price, storage, or SNS failures
must not set it.

## Proposed schema: AlertHistory (TV2)

Keys: PK `alert_id` (String), SK `event_id` (String). Generate `event_id` as
UUID; it identifies one accepted trigger lifecycle. Add `idempotency_key`
(String, required) deterministically from alert ID + quote identity/version +
trigger cycle (e.g. SHA-256 of `alert_id|asset_id|timestamp|price|cycle`). A
conditional Put on `(alert_id,event_id)` alone prevents event-ID collision;
the engine must also conditionally claim an idempotency key. If conditional
dedupe across alert IDs is required, use a separate idempotency ledger keyed by
the key or a transactionally managed unique key; DynamoDB has no unique
secondary indexes.

| Field | Type | Req. | Meaning |
|---|---|---:|---|
| `alert_id` | String | yes | PK and source rule ID |
| `event_id` | String | yes | SK; unique event ID |
| `owner_id` | String | yes | Owner snapshot for authorization/history query |
| `portfolio_id` | String | no | Portfolio snapshot, if rule is scoped |
| `asset_id` | String | yes | Canonical evaluated asset |
| `price` | Number / decimal string | yes | Accepted quote price at trigger |
| `currency` | String | yes | Quote currency |
| `threshold` | Number / decimal string | yes | Rule threshold snapshot at trigger |
| `operator` | String | yes | Operator snapshot |
| `triggered_at` | UTC ISO string | yes | Server-side acceptance time |
| `quote_timestamp` | UTC ISO string | yes | Market quote time |
| `idempotency_key` | String | yes | Stable dedupe identity for trigger lifecycle |
| `notification_status` | String enum | yes | `PENDING`, `SENDING`, `SENT`, `FAILED`, `SUPPRESSED` |
| `notification_attempts` | integer Number | yes | Starts at 0; increment for delivery attempt |
| `last_notification_error` | String | no | Sanitized error detail; never credentials |
| `notification_sent_at` | UTC ISO string | no | Set only after successful provider response |
| `expires_at` | epoch seconds Number | no | Optional DynamoDB TTL attribute |

History is append-only for the trigger facts; delivery metadata may be updated
with conditional writes. Proposed retention is 365 days, then TTL expiry, but
TTL is asynchronous and must not be treated as an exact deletion deadline.
Confirm retention/privacy needs before enabling TTL. Do not TTL rules. Owner
history queries need an additional access path: proposed GSI
`OwnerTriggeredIndex` (PK `owner_id`, SK `triggered_at#alert_id#event_id`) with
projection of notification status and event summary. Confirm this GSI with TV2
and size its write/read cost before provisioning. Until then, query by known
alert IDs; do not Scan. History API must authorize from authenticated identity,
not trust the `owner_id` in query parameters.

## Alert Engine contract (proposed behavior)

1. Evaluate only an enabled rule with `status=ACTIVE`, a valid canonical asset
   ID, and an eligible quote. Compare finite `Decimal` values in the same
   currency. `GT` means `price > threshold`, `GTE` `>=`, `LT` `<`, and `LTE`
   `<=`; equality only triggers inclusive operators.
2. To avoid repeated sends while price stays beyond the threshold, a rule
   triggers on a false-to-true edge. Persist a per-rule `condition_met` (or
   equivalent evaluation cursor) atomically with event creation. An evaluation
   that is still true after the first trigger is not another edge. The rule
   schema includes `condition_met` for this purpose; the evaluator updates it
   conditionally with the rule version and accepted event.
3. `ONE_TIME`: first accepted edge atomically creates history and transitions
   rule to `TRIGGERED`, `enabled=false`; later evaluations do nothing. Explicit
   reset/re-arm semantics require a user-facing API and are unresolved.
   `REPEATING`: after delivery/trigger, only a later false-to-true edge may
   trigger, and only after `cooldown_seconds` since `last_triggered_at`. If
   price remains true through cooldown it does not re-notify; condition must
   first become false and then true. Alternative periodic reminders are not in
   scope without explicit approval.
4. Event creation, rule state/version update, and idempotency claim should be
   one DynamoDB transaction where possible. Use conditional version/status
   checks. Concurrent workers may evaluate the same quote; exactly one may
   create the accepted event. SNS Standard delivery is at-least-once/best
   effort and does not guarantee exactly-once email; dedupe at the engine
   boundary and expose delivery state.
5. Insert history as `PENDING`, then dispatch notification. Mark `SENT` only
   after publisher success; on transient failure use bounded exponential
   backoff with jitter and a maximum attempt count/DLQ policy configured by
   deployment. Permanent invalid destination/configuration failures go to
   `FAILED` and operational review. Retry with the same idempotency identity;
   never create a new trigger event solely because a publish retry failed.
6. Missing, malformed, future-dated, stale, or currency-mismatched quotes are
   skipped and recorded as metrics/logs, not interpreted as zero and not
   terminal rule errors. Define per-asset freshness thresholds and market
   calendar behavior in deployment configuration. A quote whose `fetched_at`
   exceeds max age or whose `timestamp` is in the future is ineligible.
7. Treat DynamoDB throttling, conditional conflicts, network timeouts, and SNS
   errors as retryable with bounded retries. On conditional conflict, reread
   the rule and quote and reevaluate; do not blindly replay stale decisions.
   Poison/malformed records go to a DLQ and must not block other rules.
8. Use UTC server time for state transitions and Decimal for all prices and
   thresholds. No FX, rounding, or float conversion is performed in trigger
   comparisons.

### Rule state transitions

| Current | Event/condition | Next | Required action |
|---|---|---|---|
| ACTIVE | user disables | DISABLED | `enabled=false`, bump version |
| DISABLED | user enables, not completed one-time | ACTIVE | `enabled=true`, bump version |
| ACTIVE | valid one-time edge accepted | TRIGGERED | create history once; disable rule |
| ACTIVE | repeating edge outside cooldown accepted | ACTIVE | create history; update last trigger |
| ACTIVE | repeating edge within cooldown | ACTIVE | suppress; no notification/event or optional SUPPRESSED audit per TV2 choice |
| ACTIVE | invalid permanent rule configuration | ERROR | disable and surface operator-visible reason |
| any non-DELETED | owner deletes | DELETED | tombstone or conditional physical delete per retention policy |
| TRIGGERED | re-arm/reset | unresolved | require explicit API/product decision; never implicit |

`enabled` and `status` must be changed atomically. A state-only transition
without accepted event must not update `last_triggered_at`.

### Read/write boundaries

- TV1 owns Portfolio, transaction, snapshot schemas, financial calculations,
  and portfolio integration contracts. TV1 is the sole writer for its tables.
- TV2 owns Market Data, LatestPrices writes, AlertRules, AlertHistory,
  evaluation, and notifications. TV2 is sole writer for LatestPrices and
  alert tables; TV1 must not mutate them.
- Alert Engine reads Portfolio by `portfolio_id` through a TV1-approved
  repository/API adapter, verifies `owner_id == rule.owner_id`, then checks
  that the rule's `asset_id` is an open holding if the rule is portfolio
  scoped. It must not infer permission from an ID. If the portfolio is
  missing, owner is missing/mismatched, or holding is absent, skip/reject the
  rule and report a non-sensitive reason. TV1's current account repository
  exposes `get_portfolio(portfolio_id)`; it has no owner-index query and no
  deployed cross-service adapter.
- Alert Engine reads LatestPrices by exact canonical `asset_id` partition key
  with a strongly consistent base-table read when immediate freshness is
  required (GSI reads are eventually consistent). Validate all required
  fixture attributes and quote freshness before comparison. Never scan all
  prices to find a symbol.
- Alert Engine may write only AlertRules/AlertHistory and notification
  delivery state. It must not update Portfolio, Transactions,
  PortfolioSnapshots, or LatestPrices. Collector writes LatestPrices; alert
  evaluation is read-only with respect to quotes.

## Example payloads

The examples show JSON transport values; DynamoDB numbers should be persisted
as Number/Decimal, not String. `owner_portfolio_key` is a derived GSI attribute.

### AlertRules item (proposed)

```json
{
  "alert_id": "alrt_01JEXAMPLEAAPL",
  "owner_id": "user_123",
  "portfolio_id": "portfolio_001",
  "asset_id": "stock:AAPL",
  "asset_symbol": "AAPL",
  "asset_type": "stock",
  "alert_type": "REPEATING",
  "operator": "GTE",
  "threshold": "250.00",
  "currency": "USD",
  "enabled": true,
  "status": "ACTIVE",
  "cooldown_seconds": 3600,
  "last_triggered_at": null,
  "created_at": "2026-12-15T03:00:00Z",
  "updated_at": "2026-12-15T03:00:00Z",
  "owner_portfolio_key": "user_123#portfolio_001",
  "version": 1,
  "last_evaluated_at": null,
  "condition_met": false
}
```

### AlertHistory item (proposed)

```json
{
  "alert_id": "alrt_01JEXAMPLEAAPL",
  "event_id": "evt_01JEXAMPLE0001",
  "owner_id": "user_123",
  "portfolio_id": "portfolio_001",
  "asset_id": "stock:AAPL",
  "price": "251.10",
  "currency": "USD",
  "threshold": "250.00",
  "operator": "GTE",
  "triggered_at": "2026-12-15T03:05:01Z",
  "quote_timestamp": "2026-12-15T03:05:00Z",
  "idempotency_key": "sha256:4f10f72a-example",
  "notification_status": "PENDING",
  "notification_attempts": 0,
  "expires_at": 1828849501
}
```

### Alert Engine input (proposed normalized envelope)

```json
{
  "evaluation_id": "eval_01JEXAMPLE0001",
  "evaluated_at": "2026-12-15T03:05:01Z",
  "rule": {
    "alert_id": "alrt_01JEXAMPLEAAPL",
    "owner_id": "user_123",
    "portfolio_id": "portfolio_001",
    "asset_id": "stock:AAPL",
    "asset_symbol": "AAPL",
    "asset_type": "stock",
    "alert_type": "REPEATING",
    "operator": "GTE",
    "threshold": "250.00",
    "currency": "USD",
    "enabled": true,
    "status": "ACTIVE",
    "cooldown_seconds": 3600,
    "condition_met": false,
    "version": 1
  },
  "portfolio": {
    "portfolio_id": "portfolio_001",
    "owner_id": "user_123",
    "currency": "USD",
    "open_asset_ids": ["stock:AAPL"]
  },
  "quote": {
    "asset_id": "stock:AAPL",
    "symbol": "AAPL",
    "asset_type": "stock",
    "price": "251.10",
    "currency": "USD",
    "timestamp": "2026-12-15T03:05:00Z",
    "fetched_at": "2026-12-15T03:05:00Z",
    "source": "provider-example"
  },
  "max_quote_age_seconds": 120
}
```

### Alert Engine result (proposed)

```json
{
  "evaluation_id": "eval_01JEXAMPLE0001",
  "alert_id": "alrt_01JEXAMPLEAAPL",
  "outcome": "TRIGGERED",
  "reason": "CONDITION_FALSE_TO_TRUE",
  "event_id": "evt_01JEXAMPLE0001",
  "idempotency_key": "sha256:4f10f72a-example",
  "rule_status": "ACTIVE",
  "notification_status": "PENDING",
  "evaluated_at": "2026-12-15T03:05:01Z"
}
```

Suggested outcomes: `TRIGGERED`, `NOT_MET`, `DUPLICATE`, `COOLDOWN`,
`DISABLED`, `STALE_PRICE`, `MISSING_PRICE`, `OWNERSHIP_MISMATCH`,
`INVALID_INPUT`, `RETRYABLE_ERROR`. Do not expose sensitive owner data in logs.

## Sequence diagram (proposed)

```mermaid
sequenceDiagram
    autonumber
    participant EB as EventBridge / evaluator trigger
    participant E as Alert Engine (TV2)
    participant R as AlertRules (DynamoDB)
    participant P as Portfolio adapter (TV1 read-only)
    participant L as LatestPrices (TV2)
    participant H as AlertHistory (DynamoDB)
    participant SNS as SNS / notification provider
    EB->>E: evaluation request
    E->>R: query eligible rules
    R-->>E: enabled ACTIVE rules
    E->>P: get portfolio and owner (if scoped)
    P-->>E: portfolio owner, currency, open asset IDs
    E->>L: GetItem(asset_id)
    L-->>E: normalized quote
    E->>E: validate identity, currency, freshness, Decimal condition
    alt eligible false-to-true edge
        E->>H: conditional transaction: idempotency + event PENDING + rule state
        H-->>E: accepted once
        E->>SNS: publish notification with stable event ID
        SNS-->>E: provider result
        E->>H: update delivery status/attempt metadata
    else duplicate, stale, disabled, unauthorized, or condition false
        E->>E: emit outcome metric; do not notify
    end
```

## Edge cases and acceptance criteria for TV2

1. All four operators correctly handle equality boundaries using Decimal.
2. Reject float/NaN/Infinity, non-positive threshold/quote, invalid currency,
   malformed timestamp, inconsistent asset ID/symbol/type, unknown enum, and
   missing required fields.
3. Missing quote, stale quote, future quote, mismatched currency, and quote
   older than stored latest value do not trigger; absent price never becomes 0.
4. `enabled=false`, `DISABLED`, `TRIGGERED` one-time, `DELETED`, and `ERROR`
   rules never publish.
5. One-time rule creates exactly one logical history event under duplicate
   delivery and concurrent evaluation; it becomes `TRIGGERED` and disabled.
6. Repeating rule triggers once per false-to-true cycle; staying beyond
   threshold across cooldown does not spam. A new edge inside cooldown is
   suppressed; a later edge after cooldown can trigger.
7. Duplicate scheduler invocation, same quote delivered twice, and retry after
   timeout reuse idempotency identity; no second logical history event.
8. Concurrent workers and stale rule versions produce one accepted transition;
   losing worker rereads/re-evaluates and does not send.
9. Transient DynamoDB/SNS errors retry within configured bounds; exhausted
   messages reach DLQ/operational path without blocking other rules. SNS
   success followed by status-update failure is safely retried/deduplicated
   to the extent the provider supports stable message dedupe; SNS Standard
   cannot promise exactly-once delivery.
10. Portfolio alert rejects missing portfolio, absent owner, owner mismatch,
    currency mismatch, and asset not currently held; no writes to portfolio
    or LatestPrices occur.
11. Asset-scoped alerts (no portfolio_id) still require authenticated owner
    and cannot reveal another owner's rules/history.
12. `last_triggered_at` changes only on accepted event; history captures the
    threshold/operator/quote values that were evaluated at acceptance.
13. TTL is optional, numeric epoch seconds, and retention test accounts for
    asynchronous expiry; TTL never applies to active rules.
14. API authorization never accepts `owner_id` from request payload/query as
    identity; listing uses owner-scoped index/query and no full table Scan.

## Decisions requiring TV1/TV2 confirmation

The following are proposals rather than settled architecture: GSI names and
projections; `ONE_TIME`/`REPEATING` enum names; whether portfolio alerts require
an open holding (recommended yes); default repeat cooldown (3600 seconds);
365-day history retention/TTL; exact freshness limits and market-hours
calendar; SNS retry/backoff/DLQ parameters;
one-time re-arm/reset API; whether cooldown suppressions are recorded in
history; and the read adapter/IAM boundary for TV2 access to TV1-owned
Portfolios. TV2 should not hard-code unresolved deployment values without
agreement. Until the TV1 read adapter is connected to TV2 evaluation and its
read authorization is verified, portfolio-scoped rule evaluation remains
unavailable. The adapter does not grant permission to read or write arbitrary
TV1 data.

## Implementation status (market-alert branch)

| Area | Status | Evidence |
|---|---|---|
| Collector, LatestPrices writes, S3 price history, EventBridge schedule, SNS email subscription | Implemented and deployed in AWS Learner Lab | `docs/evidence/week2/` |
| Alert rule validation, evaluation, state machine, history and notification worker | Implemented locally, unit-tested with mocks | `tests/alerts/` |
| AlertRules / AlertHistory live DynamoDB integration | TV2 Week 3 evidence records deployed tables and a sample event; this integration run did not re-query them | `docs/evidence/week3/` |
| AlertHistory delivery fields | Code uses `attempts`, lease, lock token, and `last_error`; proposed `idempotency_key`, `notification_attempts`, and TTL fields are not implemented | `backend/alerts/alert_history_repo.py` |
| GSI `OwnerUpdatedIndex` / `OwnerTriggeredIndex` | Not created; `AlertRulesRepository` currently uses `scan()` | none |
| Alert API (create, list, update, delete rules) | Not implemented | none |
| Portfolio ownership and open-holding check for portfolio-scoped alerts | TV1 read adapter exists; it is not connected to TV2 evaluation and cross-account IAM is unverified | `backend/portfolio/read_adapter.py`; system tests verify the adapter boundary only |

## Open decisions

| Decision | Status | Planned |
|---|---|---|
| GSI names and projections | Not confirmed | Week 3 |
| Default repeating cooldown (3600 s) | Proposed | Week 3 |
| History retention / TTL (365 days) | Proposed | Week 3 |
| Per-asset freshness limits and market-hours calendar | Not confirmed | Week 3 |
| SNS retry / backoff / DLQ parameters | Not confirmed | Week 3 |
| One-time rule re-arm API | Not confirmed | Week 3 |
| TV2 read adapter / IAM for Portfolios | Adapter contract exists; TV2 integration and AWS permissions remain unverified | Week 3 |
## Responsibility split

- **TV1:** Portfolio schema and service, transaction ledger, financial
  semantics/calculations, Portfolio ownership/authorization source, and the
  integration contract/read adapter for Portfolio access.
- **TV2:** Market Data ingestion/normalization and LatestPrices writes, alert
  API, AlertRules, AlertHistory, Alert Engine, scheduler, notification delivery,
  retry/DLQ/monitoring, and tests for the TV2-owned behavior.
- Both members review shared contract changes. Existing TV1 Portfolio and
  LatestPrices schemas are preserved.
