import json
import logging

from backend.market_data.market_data_service import MarketDataService
from backend.market_data.normalizer import MarketDataNormalizer
from backend.market_data.twelve_data_provider import TwelveDataProvider


logger = logging.getLogger(__name__)


def _latest_price_outcome(result):
    outcome = result.get("latest_price_outcome")
    if outcome is not None:
        return outcome
    if result.get("latest_price_status") == "SKIPPED_OLDER_TIMESTAMP":
        return "skipped_older"
    return None


def _latest_price_outcome_counts(results):
    outcomes = (
        "inserted",
        "updated",
        "refreshed",
        "skipped_older",
        "unchanged",
        "conflict",
        "failed",
    )
    counts = {outcome: 0 for outcome in outcomes}
    for result in results:
        outcome = _latest_price_outcome(result)
        if outcome in counts:
            counts[outcome] += 1
    return counts


class PriceCollector:
    ASSETS = {
        "stock:AAPL": {
            "symbol": "AAPL",
            "asset_type": "stock",
            "currency": "USD",
        },
        "stock:TSLA": {
            "symbol": "TSLA",
            "asset_type": "stock",
            "currency": "USD",
        },
        "crypto:BTC": {
            "symbol": "BTCUSDT",
            "asset_type": "crypto",
            "currency": "USD",
        },
        "crypto:ETH": {
            "symbol": "ETHUSDT",
            "asset_type": "crypto",
            "currency": "USD",
        },
    }

    def __init__(
        self,
        market_data_service=None,
        stock_provider=None,
        latest_prices_repo=None,
        price_history_repo=None,
    ):
        self.market_data = (
            market_data_service or MarketDataService()
        )
        self.stock_provider = (
            stock_provider or TwelveDataProvider()
        )
        self.latest_prices_repo = latest_prices_repo
        self.price_history_repo = price_history_repo

        if self.latest_prices_repo is None:
            raise ValueError("LatestPricesRepository is required")

        if self.price_history_repo is None:
            raise ValueError("PriceHistoryRepository is required")

    def _collect_stock(self, asset_id, config):
        symbol = config["symbol"]
        quote = self.stock_provider.get_latest_price(symbol)

        if quote.get("currency") != "USD":
            raise ValueError(
                f"Unsupported stock currency for {symbol}"
            )

        normalized = MarketDataNormalizer.normalize(
            asset_id=asset_id,
            symbol=symbol,
            asset_type="stock",
            provider_data=quote,
        )

        return normalized

    def _collect_crypto(self, asset_id, config):
        symbol = config["symbol"]

        normalized = self.market_data.get_crypto_price_usd(
            asset_id,
            symbol,
        )

        return normalized

    def _collect_history(self, asset_id, config):
        symbol = config["symbol"]
        if config["asset_type"] == "stock":
            return self.stock_provider.get_historical_prices(
                symbol,
                interval="1day",
                outputsize=30,
            )
        return self.market_data.kraken.get_historical_prices(
            symbol,
            interval="1d",
            limit=30,
        )

    def collect_asset(self, asset_id, config):
        fetch_status = "failed"
        latest_price_status = "not_attempted"
        latest_price_saved = False
        history_status = "not_attempted"
        failure_stage = "provider_fetch"

        try:
            if config["asset_type"] == "stock":
                normalized = self._collect_stock(asset_id, config)
            else:
                normalized = self._collect_crypto(asset_id, config)

            fetch_status = "success"
            failure_stage = "latest_price_write"

            detailed_save = getattr(
                self.latest_prices_repo,
                "save_price_with_status",
                None,
            )
            if callable(detailed_save):
                detailed_result = detailed_save(normalized)
            else:
                detailed_result = None

            if isinstance(detailed_result, str):
                latest_price_status = detailed_result
            elif isinstance(detailed_result, bool):
                # A few adapters kept the original bool method while adding
                # this optional hook. Accept that transition shape without
                # issuing a second write.
                latest_price_status = (
                    "updated" if detailed_result else "skipped_older"
                )
            elif callable(detailed_save):
                raise RuntimeError(
                    "LatestPrices write returned an unknown outcome"
                )
            else:
                # Keep compatibility with existing repository adapters that
                # expose the original boolean save_price interface.
                latest_price_status = (
                    "updated"
                    if self.latest_prices_repo.save_price(normalized)
                    else "skipped_older"
                )
            latest_price_saved = latest_price_status in {
                "inserted",
                "updated",
                "refreshed",
            }
            if latest_price_status == "failed":
                raise RuntimeError("LatestPrices write could not be completed")
            if latest_price_status not in {
                "inserted",
                "updated",
                "refreshed",
                "skipped_older",
                "unchanged",
                "conflict",
            }:
                raise RuntimeError("LatestPrices write returned an unknown outcome")

            failure_stage = "history_fetch"
            candles = self._collect_history(asset_id, config)
            history_currency = "USD"

            failure_stage = "history_write"

            history_candles = [
                {
                    **candle,
                    "currency": history_currency,
                }
                for candle in candles
            ]

            history_key = self.price_history_repo.save_history(
                asset_id,
                history_candles,
            )
            history_status = "saved"

            result = {
                "asset_id": asset_id,
                "fetch_status": fetch_status,
                "latest_price_saved": latest_price_saved,
                "latest_price_outcome": latest_price_status,
                "history_status": history_status,
                "history_saved": True,
                "history_key": history_key,
                "status": (
                    "FAILED"
                    if latest_price_status == "conflict"
                    else "SUCCESS"
                ),
            }
            if latest_price_status == "skipped_older":
                result["latest_price_status"] = "SKIPPED_OLDER_TIMESTAMP"

            logger.info(
                json.dumps({
                    "event": "price_collection_outcome",
                    "asset_id": asset_id,
                    "status": result["status"].lower(),
                    "fetch_status": fetch_status,
                    "latest_price_outcome": latest_price_status,
                    "history_status": history_status,
                }, sort_keys=True),
            )

            return result

        except Exception as exc:
            if failure_stage == "latest_price_write":
                latest_price_status = "failed"
            elif failure_stage in {"history_fetch", "history_write"}:
                history_status = "failed"

            logger.error(
                json.dumps({
                    "event": "price_collection_outcome",
                    "asset_id": asset_id,
                    "status": "failed",
                    "failure_stage": failure_stage,
                    "error_type": type(exc).__name__,
                    "fetch_status": fetch_status,
                    "latest_price_outcome": latest_price_status,
                    "history_status": history_status,
                }, sort_keys=True),
            )

            return {
                "asset_id": asset_id,
                "fetch_status": fetch_status,
                "latest_price_saved": latest_price_saved,
                "latest_price_outcome": latest_price_status,
                "history_status": history_status,
                "status": "FAILED",
                "error": str(exc),
            }

    def collect_all(self):
        results = []

        for asset_id, config in self.ASSETS.items():
            results.append(
                self.collect_asset(asset_id, config)
            )

        successful = sum(
            result["status"] == "SUCCESS"
            for result in results
        )
        failed = sum(
            result["status"] == "FAILED"
            for result in results
        )
        latest_price_written = sum(
            result.get("latest_price_saved", False)
            for result in results
        )
        latest_price_skipped = sum(
            _latest_price_outcome(result)
            in {"skipped_older", "unchanged"}
            for result in results
        )
        latest_price_conflicts = sum(
            _latest_price_outcome(result) == "conflict"
            for result in results
        )
        latest_price_outcomes = _latest_price_outcome_counts(results)

        summary = {
            "total": len(results),
            "successful": successful,
            "fetch_successful": sum(
                result.get(
                    "fetch_status",
                    "success" if result.get("status") == "SUCCESS" else None,
                ) == "success"
                for result in results
            ),
            "latest_price_written": latest_price_written,
            "latest_price_skipped": latest_price_skipped,
            "latest_price_conflicts": latest_price_conflicts,
            "latest_price_outcomes": latest_price_outcomes,
            "failed": failed,
            "results": results,
        }
        logger.info(
            json.dumps({
                "event": "price_collector_summary",
                **{key: summary[key] for key in (
                    "total",
                    "successful",
                    "fetch_successful",
                    "latest_price_written",
                    "latest_price_skipped",
                    "latest_price_conflicts",
                    "failed",
                )},
                "latest_price_outcomes": latest_price_outcomes,
            }, sort_keys=True),
        )
        return summary
