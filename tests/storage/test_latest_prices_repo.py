
from copy import deepcopy
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from backend.storage.latest_prices_repo import LatestPricesRepository


@pytest.fixture
def mock_table():
    table = MagicMock()
    table.meta.client.exceptions.ConditionalCheckFailedException = (
        type("ConditionalCheckFailedException", (Exception,), {})
    )
    return table


@pytest.fixture
def repository(mock_table):
    return LatestPricesRepository(mock_table)


@pytest.fixture
def valid_price():
    return {
        "asset_id": "crypto:BTC",
        "symbol": "BTCUSDT",
        "asset_type": "crypto",
        "price": Decimal("50000.123456"),
        "currency": "USD",
        "timestamp": "2026-12-14T10:00:00+00:00",
        "fetched_at": "2026-12-14T10:00:05+00:00",
        "source": "kraken",
    }


def _conditional_failure(repository):
    return repository.table.meta.client.exceptions.ConditionalCheckFailedException()


def _existing(valid_price, **updates):
    return {**deepcopy(valid_price), **updates}


def _condition_attributes(condition):
    expression = condition.get_expression()
    attributes = set()

    for value in expression.get("values", ()):
        if hasattr(value, "name"):
            attributes.add(value.name)
        elif hasattr(value, "get_expression"):
            attributes.update(_condition_attributes(value))

    return attributes


def test_save_price_success(repository, mock_table, valid_price):
    result = repository.save_price(valid_price)

    assert result is True
    mock_table.put_item.assert_called_once()

    saved_item = mock_table.put_item.call_args.kwargs["Item"]
    assert saved_item["price"] == Decimal("50000.123456")


def test_save_price_uses_conditional_expression(
    repository, mock_table, valid_price
):
    repository.save_price(valid_price)

    condition = mock_table.put_item.call_args.kwargs["ConditionExpression"]
    assert condition is not None


def test_insert_new_asset(repository, mock_table, valid_price):
    assert repository.save_price_with_status(valid_price) == "inserted"
    assert mock_table.put_item.call_count == 1
    assert repository.save_price(valid_price) is True


def test_update_when_provider_timestamp_is_newer(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        None,
    ]

    valid_price["timestamp"] = "2026-12-14T10:05:00Z"

    assert repository.save_price_with_status(valid_price) == "updated"
    assert mock_table.put_item.call_count == 2


def test_same_timestamp_and_quote_refreshes_only_fetched_at(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price)
    }

    result = repository.save_price_with_status({
        **valid_price,
        "fetched_at": "2026-12-14T10:02:05Z",
    })

    assert result == "refreshed"

    update = mock_table.update_item.call_args.kwargs

    assert update["UpdateExpression"] == "SET #fetched_at = :fetched_at"
    assert update["ExpressionAttributeNames"] == {
        "#fetched_at": "fetched_at"
    }
    assert update["ExpressionAttributeValues"] == {
        ":fetched_at": "2026-12-14T10:02:05.000000Z"
    }

    assert {
        "timestamp",
        "symbol",
        "asset_type",
        "price",
        "currency",
        "source",
        "fetched_at",
    }.issubset(_condition_attributes(update["ConditionExpression"]))


def test_same_timestamp_with_newer_twelvedata_price_is_updated(
    repository, mock_table, valid_price
):
    incoming = {
        **valid_price,
        "source": "twelvedata",
        "price": Decimal("343.39999"),
        "fetched_at": "2026-12-14T10:02:05Z",
    }

    existing = _existing(
        incoming,
        price=Decimal("343.20"),
        fetched_at="2026-12-14T10:01:05Z",
    )

    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {"Item": existing}

    result = repository.save_price_with_status(incoming)

    assert result == "updated"

    update = mock_table.update_item.call_args.kwargs

    assert "price" in update["UpdateExpression"]
    assert "fetched_at" in update["UpdateExpression"]
    assert update["ExpressionAttributeValues"][":price"] == Decimal(
        "343.39999"
    )
    assert (
        update["ExpressionAttributeValues"][":fetched_at"]
        == "2026-12-14T10:02:05.000000Z"
    )


def test_same_timestamp_twelvedata_price_conflicts_with_other_source(
    repository, mock_table, valid_price
):
    incoming = {
        **valid_price,
        "source": "twelvedata",
        "price": Decimal("343.39999"),
        "fetched_at": "2026-12-14T10:02:05Z",
    }

    existing = _existing(
        incoming,
        source="kraken",
        price=Decimal("343.20"),
        fetched_at="2026-12-14T10:01:05Z",
    )

    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {"Item": existing}

    result = repository.save_price_with_status(incoming)

    assert result == "conflict"
    mock_table.update_item.assert_not_called()


def test_older_timestamp_is_rejected_without_refresh(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price, timestamp="2026-12-14T10:10:00Z")
    }

    assert repository.save_price_with_status(valid_price) == "skipped_older"
    mock_table.update_item.assert_not_called()


def test_save_price_rejects_older_data(repository, mock_table, valid_price):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price, timestamp="2026-12-14T10:10:00Z")
    }

    assert repository.save_price(valid_price) is False


def test_fetched_at_never_moves_backwards(
    repository, mock_table, valid_price
):
    newer_fetch = "2026-12-14T10:10:00Z"

    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price, fetched_at=newer_fetch)
    }

    assert repository.save_price_with_status(valid_price) == "unchanged"
    mock_table.update_item.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        {"price": Decimal("50001")},
        {"source": "different-provider"},
    ],
)
def test_same_timestamp_with_different_quote_is_conflict(
    repository, mock_table, valid_price, change
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.update_item.side_effect = _conditional_failure(repository)
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price, **change)
    }

    assert repository.save_price_with_status(valid_price) == "conflict"


def test_concurrent_newer_write_is_not_overwritten(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.update_item.side_effect = _conditional_failure(repository)
    mock_table.get_item.return_value = {
        "Item": _existing(
            valid_price,
            timestamp="2026-12-14T10:03:00Z",
            price=Decimal("51000"),
            fetched_at="2026-12-14T10:03:05Z",
        )
    }

    assert repository.save_price_with_status(valid_price) == "skipped_older"
    assert mock_table.get_item.call_args.kwargs["ConsistentRead"] is True


def test_cached_or_older_fetch_does_not_refresh(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.update_item.side_effect = _conditional_failure(repository)
    mock_table.get_item.return_value = {
        "Item": _existing(valid_price, fetched_at="2026-12-14T10:01:00Z")
    }

    assert repository.save_price_with_status(valid_price) == "unchanged"


def test_conditional_check_failures_are_classified(
    repository, mock_table, valid_price
):
    mock_table.put_item.side_effect = [
        _conditional_failure(repository),
        _conditional_failure(repository),
    ]
    mock_table.update_item.side_effect = _conditional_failure(repository)
    mock_table.get_item.return_value = {"Item": _existing(valid_price)}

    assert repository.save_price_with_status(valid_price) == "unchanged"


def test_save_price_boolean_api_remains_compatible(
    repository, mock_table, valid_price
):
    assert repository.save_price(valid_price) is True
    assert isinstance(repository.save_price(valid_price), bool)


def test_get_price_success(repository, mock_table, valid_price):
    expected = repository._validate_item(valid_price)
    mock_table.get_item.return_value = {"Item": expected}

    result = repository.get_price("crypto:BTC")

    assert result == expected
    mock_table.get_item.assert_called_once_with(
        Key={"asset_id": "crypto:BTC"}
    )


def test_get_price_not_found(repository, mock_table):
    mock_table.get_item.return_value = {}

    assert repository.get_price("crypto:BTC") is None


@pytest.mark.parametrize(
    "price",
    [
        Decimal("0"),
        Decimal("-10"),
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_save_price_rejects_invalid_price(
    repository, mock_table, valid_price, price
):
    valid_price["price"] = price

    with pytest.raises(ValueError):
        repository.save_price_with_status(valid_price)

    mock_table.put_item.assert_not_called()


def test_save_price_rejects_invalid_asset_type(
    repository, mock_table, valid_price
):
    valid_price["asset_type"] = "forex"

    with pytest.raises(ValueError):
        repository.save_price_with_status(valid_price)

    mock_table.put_item.assert_not_called()


def test_save_price_rejects_non_usd_currency(
    repository, mock_table, valid_price
):
    valid_price["currency"] = "USDT"

    with pytest.raises(ValueError):
        repository.save_price_with_status(valid_price)

    mock_table.put_item.assert_not_called()


def test_save_price_rejects_timestamp_without_timezone(
    repository, mock_table, valid_price
):
    valid_price["timestamp"] = "2026-12-14T10:00:00"

    with pytest.raises(ValueError):
        repository.save_price_with_status(valid_price)

    mock_table.put_item.assert_not_called()


def test_get_price_rejects_empty_asset_id(repository, mock_table):
    with pytest.raises(ValueError):
        repository.get_price("")

    mock_table.get_item.assert_not_called()


def test_get_price_validates_full_contract_and_requested_asset_id(
    repository, mock_table, valid_price
):
    mock_table.get_item.return_value = {
        "Item": {**valid_price, "asset_id": "crypto:ETH"}
    }

    with pytest.raises(ValueError, match="does not match requested key"):
        repository.get_price("crypto:BTC")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("price", Decimal("NaN")),
        ("currency", "EUR"),
        ("timestamp", "2026-12-14T10:00:00"),
        ("fetched_at", "not-a-timestamp"),
    ],
)
def test_get_price_rejects_invalid_contract_fields(
    repository, mock_table, valid_price, field, value
):
    mock_table.get_item.return_value = {
        "Item": {**valid_price, field: value}
    }

    with pytest.raises(ValueError):
        repository.get_price("crypto:BTC")
