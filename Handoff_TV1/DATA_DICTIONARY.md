# Data Dictionary

Dataset: Binance Spot Klines
Format: Apache Parquet
Timezone: UTC

| Column | Data type | Description |
|---|---|---|
| open_time_ms | int64 | Candle opening time, Unix milliseconds (all files) |
| open_time | timestamp | Candle opening time in UTC |
| open | float64 | Opening price |
| high | float64 | Highest price during the candle |
| low | float64 | Lowest price during the candle |
| close | float64 | Closing price |
| volume | float64 | Traded base-asset volume |
| close_time_ms | int64 | Candle closing time, Unix milliseconds (all files) |
| close_time | timestamp | Candle closing time in UTC |
| quote_volume | float64 | Traded quote-asset volume |
| number_of_trades | int64 | Number of trades |
| taker_buy_base | float64 | Taker-buy volume in base asset |
| taker_buy_quote | float64 | Taker-buy volume in quote asset |
| ignore | int64 | Reserved/source field retained for fidelity |

Notes:
- BTCUSDT, ETHUSDT and SOLUSDT are included.
- Intervals: 1h and 1d.
- Prices and volumes are stored as float64.
- Do not interpret missing candles as zero-price candles.
- Binance source ZIPs from 2025-01 use microseconds; this dataset stores them
  as milliseconds (divided by 1000, floor) so all files use the same unit.
- close_time is open_time + interval - 1 ms, except for 15 candles next to
  exchange outages where the source has an earlier or irregular close_time.
