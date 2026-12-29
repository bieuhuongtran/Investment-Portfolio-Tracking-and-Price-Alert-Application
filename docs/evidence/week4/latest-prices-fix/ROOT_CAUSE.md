# Root cause audit: LatestPrices freshness

## Finding

The repository confirms a code-level cause that matches the reported stale
AAPL behavior:

1. `TwelveDataProvider.get_latest_price` converts the provider's quote time
   into `timestamp` and sets `fetched_at` after the successful request.
2. For a repeated quote, the provider can return the same market timestamp,
   price, and metadata while `fetched_at` advances.
3. The old `LatestPricesRepository.save_price` condition accepted only a
   missing timestamp or a strictly newer timestamp. Equal timestamps failed
   the condition, so DynamoDB retained the old `fetched_at`.
4. TV1 checks age using `fetched_at`. After 900 seconds, the existing stale
   error is correct for the item that TV1 read.

The previous collector summary counted a completed provider fetch as success
without exposing whether LatestPrices was inserted, updated, or rejected.
Thus a `200` / `4 of 4` report did not prove that the four rows became fresh.

Crypto and stock both use the same repository. The Kraken implementation
currently creates a new market timestamp for its quote path, so the equal
timestamp pattern is most directly expected for stock quotes. Both asset
types are covered by collector tests.

## Evidence boundary

The provider, normalizer, repository, collector, and TV1 freshness code were
inspected. Regression tests exercise an equal-timestamp/equal-quote refresh
and a TV1 P&L read after refresh. No AWS API was called in this session, so
the live `LatestPrices` items, Lambda configuration, CloudWatch logs, and
cross-account read permissions remain unverified. Other live causes such as
an incorrect table ARN/region, an older deployed package, or an account
configuration mismatch have not been ruled out.

## Corrected behavior

- Missing asset: conditional insert.
- Newer quote timestamp: conditional item update.
- Same timestamp and identical quote fields: conditional update of only
  `fetched_at`, when the new successful-fetch time is later.
- Older timestamp: keep the current record and its `fetched_at`.
- Same timestamp with changed price or quote metadata: report `conflict`.
- Equal or older `fetched_at`: report `unchanged`; do not refresh.
- Provider or DynamoDB failure: report failure; do not claim a write succeeded.
- Conditional races: reread consistently and do not replace a concurrent
  newer quote.

TV1's 900 second freshness checks and stale response remain intact.
