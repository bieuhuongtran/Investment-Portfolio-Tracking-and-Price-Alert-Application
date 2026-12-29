
import json
import logging

from backend.collector.collector_runtime import build_price_collector


logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, context):
    try:
        collector = build_price_collector()
        result = collector.collect_all()

        logger.info(
            json.dumps({
                "event": "collector_execution_completed",
                "total": result["total"],
                "successful": result["successful"],
                "fetch_successful": result.get(
                    "fetch_successful", result["successful"]
                ),
                "latest_price_written": result.get(
                    "latest_price_written", result["successful"]
                ),
                "latest_price_skipped": result.get(
                    "latest_price_skipped", 0
                ),
                "latest_price_conflicts": result.get(
                    "latest_price_conflicts", 0
                ),
                "latest_price_outcomes": result.get(
                    "latest_price_outcomes", {}
                ),
                "failed": result["failed"],
            }, sort_keys=True),
        )

        partial_result = (
            result["failed"] > 0
            or result.get("latest_price_skipped", 0) > 0
            or result.get("latest_price_conflicts", 0) > 0
        )

        return {
            "statusCode": 207 if partial_result else 200,
            "body": json.dumps(result, default=str),
        }

    except Exception as exc:
        logger.error(json.dumps({
            "event": "collector_execution_failed",
            "error_type": type(exc).__name__,
        }, sort_keys=True))

        return {
            "statusCode": 500,
            "body": json.dumps({
                "status": "ERROR",
                "message": "Collector execution failed",
            }),
        }
