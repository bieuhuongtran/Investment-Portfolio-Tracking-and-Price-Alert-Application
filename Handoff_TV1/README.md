# Binance Spot Klines Dataset

## 1. Overview

Prepared dataset for TV1. Version 1.1 (see Section 7).

- Source: Binance Public Data
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT
- Intervals: 1h, 1d
- Coverage: January 2021 to November 2026
- Timezone: UTC
- Format: Apache Parquet
- Parquet files: 426
- Total rows: 161,958

## 2. Directory Structure

```text
Handoff_TV1/
├── Processed/
│   ├── symbol=BTCUSDT/
│   ├── symbol=ETHUSDT/
│   └── symbol=SOLUSDT/
├── reports/
├── manifest.json
├── DATA_DICTIONARY.md
└── README.md
```

Each Parquet file is partitioned by:

symbol / interval / year / month

## 3. Data Quality

Current quality status:

- PASS: 408
- KNOWN_GAP: 18
- REVIEW: 0
- FAIL: 0

The KNOWN_GAP classification represents files containing
known missing candle timestamps. Missing candles were not
synthetically generated or interpolated.

See reports/missing_candles_report.json for the exact missing timestamps.

## 4. Validation

Independent Parquet validation completed successfully.

- 426/426 conversions passed.
- All Parquet files were readable.
- Row counts and schemas matched.
- Prices, volumes and counts match the source ZIP files exactly.
- Timestamps match the source ZIP files after normalisation to milliseconds (see Section 7).
- No missing Parquet files.
- No duplicate report records.

See parquet_validation_report.json.

## 5. Important Notes

- All timestamps use UTC.
- Do not assume the dataset has no missing candles.
- Do not replace missing candles with fabricated values.
- All *_ms columns are Unix milliseconds in every file, 2021-2026.
- For 15 candles next to exchange outages, close_time is not open_time + interval - 1 ms
  (Binance source behaviour). Do not derive close_time from open_time.
- The original ZIP files are retained separately and are
  not included in this handoff package.
- manifest.json contains each Parquet path, row count,
  schema, file size and SHA-256 checksum.

## 6. Files

- manifest.json: Dataset inventory and checksums
- DATA_DICTIONARY.md: Column definitions
- reports/quality_report.csv: Quality status of every file
- reports/missing_candles_report.json: Exact missing candle timestamps
- reports/final_quality_summary.json: Quality status totals
- reports/parquet_validation_report.json: Parquet validation result

## 7. Revision history

Version 1.1
- From 2025-01 the Binance source ZIPs store timestamps in microseconds.
  Version 1.0 read them as milliseconds, so open_time / close_time were wrong
  in 138 files (2025-01 to 2026-11).
- Fixed: open_time_ms / close_time_ms divided by 1000 (floor), and
  open_time / close_time recomputed from them. close_time of these files
  therefore ends in .999 (sub-millisecond digits dropped).
- Prices, volumes, trade counts and row counts are unchanged.
- The other 288 files are byte-identical to version 1.0.
- reports/quality_report.csv regenerated with the final per-file statuses
  (the 1.0 copy was an outdated partial export).
