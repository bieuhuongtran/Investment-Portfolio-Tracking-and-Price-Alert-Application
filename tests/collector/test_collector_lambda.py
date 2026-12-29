
import json
from unittest.mock import Mock

from backend.collector import collector_lambda


def test_lambda_handler_all_success(monkeypatch):
    collector = Mock()
    collector.collect_all.return_value = {
        "total": 4,
        "successful": 4,
        "failed": 0,
        "results": [],
    }

    monkeypatch.setattr(
        collector_lambda,
        "build_price_collector",
        lambda: collector,
    )

    response = collector_lambda.lambda_handler({}, None)

    assert response["statusCode"] == 200
    assert json.loads(response["body"])["successful"] == 4


def test_lambda_handler_partial_failure(monkeypatch):
    collector = Mock()
    collector.collect_all.return_value = {
        "total": 4,
        "successful": 3,
        "failed": 1,
        "results": [],
    }

    monkeypatch.setattr(
        collector_lambda,
        "build_price_collector",
        lambda: collector,
    )

    response = collector_lambda.lambda_handler({}, None)

    assert response["statusCode"] == 207
    assert json.loads(response["body"])["failed"] == 1


def test_lambda_handler_reports_fetch_success_with_skipped_price_write(
    monkeypatch,
):
    collector = Mock()
    collector.collect_all.return_value = {
        "total": 4,
        "successful": 4,
        "fetch_successful": 4,
        "latest_price_written": 0,
        "latest_price_skipped": 4,
        "latest_price_conflicts": 0,
        "failed": 0,
        "results": [],
    }
    monkeypatch.setattr(
        collector_lambda,
        "build_price_collector",
        lambda: collector,
    )

    response = collector_lambda.lambda_handler({}, None)

    assert response["statusCode"] == 207
    body = json.loads(response["body"])
    assert body["fetch_successful"] == 4
    assert body["latest_price_written"] == 0
    assert body["latest_price_skipped"] == 4


def test_lambda_handler_runtime_error(monkeypatch):
    def raise_error():
        raise RuntimeError("Test runtime error")

    monkeypatch.setattr(
        collector_lambda,
        "build_price_collector",
        raise_error,
    )

    response = collector_lambda.lambda_handler({}, None)

    assert response["statusCode"] == 500
    assert json.loads(response["body"])["status"] == "ERROR"
