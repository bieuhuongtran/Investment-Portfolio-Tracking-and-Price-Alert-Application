# Week 4 test results

Run in the isolated `fix/week4-latest-prices-freshness` worktree with the
Python environment resolved from `requirements.lock.txt`.

| Check | Result |
|---|---|
| Targeted repository, collector, Lambda, portfolio and integration regression tests | 79 passed |
| Full pytest suite | 503 passed, 1 skipped, 14.61 seconds |
| Backend coverage with branches enabled | 83% total; 3,147 statements, 432 missed, 1,106 branches, 247 partial |
| `python -m compileall -q backend tests scripts` | Passed |
| `python -m pip check` | No broken requirements |
| `sam validate --lint --template-file infrastructure/portfolio.yaml` | Valid SAM template |
| `sam build --template-file infrastructure/portfolio.yaml` | Build succeeded |

The skipped test is `tests/integration/test_latest_prices_aws.py` with reason
`AWS integration tests are disabled`. It is guarded by
`RUN_AWS_INTEGRATION_TESTS=1`; it was not enabled, so no production DynamoDB
test ran.

The collector package was built for Python 3.13 on Linux x86_64. The archive
contains the handler and runtime dependencies, including Linux `cp313`
`charset_normalizer` extensions. It contains no `.env` or Windows native
`.pyd`/`.dll` files. The package path is
`lambda_build/tv2_price_collector/TV2-PriceCollector.zip`.

Coverage is reported for `backend/` only, with branch measurement enabled.
The Week 3 worklog baseline was 82% backend branch-aware coverage; this run
reported 83%. Alert and Portfolio behavior remained covered by the full suite.

The SAM template is TV1's `infrastructure/portfolio.yaml` (Python 3.12), not
the TV2 collector. SAM build verifies that repository template. The separate
collector archive targets the TV2 runtime recorded in the existing Week 2
evidence (Python 3.13); TV2 must re-check the live Lambda configuration before
uploading it.
