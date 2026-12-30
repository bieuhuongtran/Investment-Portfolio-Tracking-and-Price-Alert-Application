
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from boto3.dynamodb.conditions import Attr


class LatestPricesRepository:
    TABLE_NAME = "LatestPrices"
    SAVE_ATTEMPTS = 3
    WRITTEN_STATUSES = {"inserted", "updated", "refreshed"}
    SAME_TIMESTAMP_PRICE_UPDATE_SOURCES = {"twelvedata"}

    REQUIRED_FIELDS = {
        "asset_id",
        "symbol",
        "asset_type",
        "price",
        "currency",
        "timestamp",
        "fetched_at",
        "source",
    }

    def __init__(self, table):
        self.table = table

    @staticmethod
    def _validate_timestamp(value, field_name):
        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string")

        try:
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError(f"Invalid {field_name}") from None

        if parsed.tzinfo is None:
            raise ValueError(
                f"{field_name} must include timezone"
            )

        utc_time = parsed.astimezone(timezone.utc)
        return utc_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    @staticmethod
    def _validate_price(value):
        try:
            price = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("Invalid price") from None

        if not price.is_finite() or price <= 0:
            raise ValueError("Price must be positive and finite")

        return price

    def _validate_item(self, item):
        if not isinstance(item, dict):
            raise ValueError("Price item must be a dictionary")

        missing = self.REQUIRED_FIELDS - item.keys()
        if missing:
            raise ValueError(
                f"Missing required fields: {sorted(missing)}"
            )

        string_fields = (
            "asset_id",
            "symbol",
            "asset_type",
            "currency",
            "source",
        )

        if not all(
            isinstance(item[field], str) and item[field].strip()
            for field in string_fields
        ):
            raise ValueError("Invalid string field")

        if item["asset_type"] not in {"stock", "crypto"}:
            raise ValueError("Unsupported asset type")

        if item["currency"] != "USD":
            raise ValueError("LatestPrices currency must be USD")

        validated_item = dict(item)
        validated_item["price"] = self._validate_price(item["price"])
        validated_item["timestamp"] = self._validate_timestamp(
            item["timestamp"], "timestamp"
        )
        validated_item["fetched_at"] = self._validate_timestamp(
            item["fetched_at"], "fetched_at"
        )

        return validated_item

    def _update_same_timestamp_quote(self, current, incoming):
        if incoming["source"] not in self.SAME_TIMESTAMP_PRICE_UPDATE_SOURCES:
            return "conflict"

        identity_fields = (
            "symbol",
            "asset_type",
            "currency",
            "source",
        )

        if any(
            current[field] != incoming[field]
            for field in identity_fields
        ):
            return "conflict"

        if current["fetched_at"] >= incoming["fetched_at"]:
            return "unchanged"

        condition = (
            Attr("timestamp").eq(current["timestamp"])
            & Attr("symbol").eq(current["symbol"])
            & Attr("asset_type").eq(current["asset_type"])
            & Attr("price").eq(current["price"])
            & Attr("currency").eq(current["currency"])
            & Attr("source").eq(current["source"])
            & Attr("fetched_at").eq(current["fetched_at"])
        )

        try:
            self.table.update_item(
                Key={"asset_id": incoming["asset_id"]},
                UpdateExpression=(
                    "SET #price = :price, "
                    "#fetched_at = :fetched_at"
                ),
                ConditionExpression=condition,
                ExpressionAttributeNames={
                    "#price": "price",
                    "#fetched_at": "fetched_at",
                },
                ExpressionAttributeValues={
                    ":price": incoming["price"],
                    ":fetched_at": incoming["fetched_at"],
                },
            )
            return "updated"

        except (
            self.table.meta.client.exceptions.ConditionalCheckFailedException
        ):
            return "retry"

    def _refresh_fetched_at(self, current, incoming):
        condition = (
            Attr("timestamp").eq(current["timestamp"])
            & Attr("symbol").eq(current["symbol"])
            & Attr("asset_type").eq(current["asset_type"])
            & Attr("price").eq(current["price"])
            & Attr("currency").eq(current["currency"])
            & Attr("source").eq(current["source"])
            & Attr("fetched_at").eq(current["fetched_at"])
        )

        try:
            self.table.update_item(
                Key={"asset_id": incoming["asset_id"]},
                UpdateExpression="SET #fetched_at = :fetched_at",
                ConditionExpression=condition,
                ExpressionAttributeNames={
                    "#fetched_at": "fetched_at"
                },
                ExpressionAttributeValues={
                    ":fetched_at": incoming["fetched_at"],
                },
            )
            return "refreshed"

        except (
            self.table.meta.client.exceptions.ConditionalCheckFailedException
        ):
            return "retry"

    def save_price_with_status(self, item):
        incoming = self._validate_item(item)

        conditional_failure = (
            self.table.meta.client.exceptions.ConditionalCheckFailedException
        )

        for _ in range(self.SAVE_ATTEMPTS):
            try:
                self.table.put_item(
                    Item=incoming,
                    ConditionExpression=Attr("asset_id").not_exists(),
                )
                return "inserted"

            except conditional_failure:
                pass

            try:
                self.table.put_item(
                    Item=incoming,
                    ConditionExpression=Attr("timestamp").lt(
                        incoming["timestamp"]
                    ),
                )
                return "updated"

            except conditional_failure:
                pass

            response = self.table.get_item(
                Key={"asset_id": incoming["asset_id"]},
                ConsistentRead=True,
            )

            current = response.get("Item")

            if current is None:
                continue

            try:
                current = self._validate_item(current)
            except ValueError:
                return "conflict"

            if current["timestamp"] > incoming["timestamp"]:
                return "skipped_older"

            if current["timestamp"] < incoming["timestamp"]:
                continue

            quote_fields = (
                "symbol",
                "asset_type",
                "price",
                "currency",
                "source",
            )

            if any(
                current[field] != incoming[field]
                for field in quote_fields
            ):
                outcome = self._update_same_timestamp_quote(
                    current,
                    incoming,
                )

                if outcome == "retry":
                    continue

                return outcome

            if current["fetched_at"] >= incoming["fetched_at"]:
                return "unchanged"

            outcome = self._refresh_fetched_at(current, incoming)

            if outcome == "retry":
                continue

            return outcome

        return "failed"

    def save_price(self, item):
        return (
            self.save_price_with_status(item)
            in self.WRITTEN_STATUSES
        )

    def get_price(self, asset_id):
        if not isinstance(asset_id, str) or not asset_id.strip():
            raise ValueError("Invalid asset_id")

        response = self.table.get_item(
            Key={"asset_id": asset_id}
        )

        item = response.get("Item")

        if item is None:
            return None

        validated_item = self._validate_item(item)

        if validated_item["asset_id"] != asset_id:
            raise ValueError(
                "LatestPrices asset_id does not match requested key"
            )

        return validated_item
