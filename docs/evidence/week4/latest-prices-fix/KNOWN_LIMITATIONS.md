# Known limitations

- The live account `184727897271` was not accessed. Deployment, the latest
  DynamoDB values, cross-account `GetItem`, and CloudWatch outcomes require
  TV2 verification.
- The equal-timestamp cause is confirmed in code and reproduced in local
  tests, but an incorrect live table ARN/region, an older Lambda deployment,
  or a mismatched account configuration could also explain the reported
  request until checked in AWS.
- A same-timestamp quote with changed price or quote metadata is returned as a
  conflict. The collector does not guess which value is authoritative; TV2
  must review provider behavior if this occurs.
- Conditional write retries are bounded to three attempts. If repeated
  concurrent writes prevent classification, the collector reports failure
  without refreshing `fetched_at`; the next scheduled collection can retry.
- Stock market `timestamp` can remain on the provider's latest quote while
  `fetched_at` records a later successful collection. The 900 second TV1
  freshness policy is unchanged.
- The package is built for the runtime and architecture recorded in the
  repository's Week 2 TV2 evidence. TV2 must verify the live configuration
  before deployment.
- `infrastructure/portfolio.yaml` is TV1's SAM template and does not define
  the TV2 collector. Its SAM build validates the repository template; the
  separate deployment zip is produced by
  `scripts/package_tv2_price_collector.ps1`.
