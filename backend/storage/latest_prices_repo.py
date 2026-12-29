
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from boto3.dynamodb.conditions import Attr


class LatestPricesRepository:
    TABLE_NAME = "LatestPrices"
    SAVE_ATTEMPTS = 3
    WRITTEN_STATUSES = {"inserted", "updated", "refreshed"}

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

        price = self._validate_price(item["price"])

        validated_item = dict(item)
        validated_item["price"] = price
        validated_item["timestamp"] = self._validate_timestamp(
            item["timestamp"], "timestamp"
        )
        validated_item["fetched_at"] = self._validate_timestamp(
            item["fetched_at"], "fetched_at"
        )

        return validated_item

    def save_price_with_status(self, item):
        """Persist a quote and return its explicit DynamoDB outcome.

        ``timestamp`` identifies the provider quote. ``fetched_at`` identifies
        a successful provider fetch. A repeat of the exact same quote may
        advance only ``fetched_at``; all write conditions are evaluated by
        DynamoDB so a racing, newer quote cannot be overwritten.
        """
        validated_item = self._validate_item(item)
        conditional_failure = (
            self.table.meta.client.exceptions.ConditionalCheckFailedException
        )

        for _ in range(self.SAVE_ATTEMPTS):
            try:
                self.table.put_item(
                    Item=validated_item,
                    ConditionExpression=Attr("asset_id").not_exists(),
                )
                return "inserted"
            except conditional_failure:
                pass

            try:
                self.table.put_item(
                    Item=validated_item,
                    ConditionExpression=Attr("timestamp").lt(
                        validated_item["timestamp"]
                    ),
                )
                return "updated"
            except conditional_failure:
                pass

            same_quote = (
                Attr("timestamp").eq(validated_item["timestamp"])
                & Attr("symbol").eq(validated_item["symbol"])
                & Attr("asset_type").eq(validated_item["asset_type"])
                & Attr("price").eq(validated_item["price"])
                & Attr("currency").eq(validated_item["currency"])
                & Attr("source").eq(validated_item["source"])
                & Attr("fetched_at").lt(validated_item["fetched_at"])
            )
            try:
                self.table.update_item(
                    Key={"asset_id": validated_item["asset_id"]},
                    UpdateExpression="SET #fetched_at = :fetched_at",
                    ConditionExpression=same_quote,
                    ExpressionAttributeNames={"#fetched_at": "fetched_at"},
                    ExpressionAttributeValues={
                        ":fetched_at": validated_item["fetched_at"],
                    },
                )
                return "refreshed"
            except conditional_failure:
                pass

            response = self.table.get_item(
                Key={"asset_id": validated_item["asset_id"]},
                ConsistentRead=True,
            )
            current = response.get("Item")
            if current is None:
                # The item may have been deleted between conditional writes.
                # Retry the conditional insert without risking an overwrite.
                continue

            try:
                current = self._validate_item(current)
            except ValueError:
                return "conflict"

            if current["timestamp"] > validated_item["timestamp"]:
                return "skipped_older"
            if current["timestamp"] < validated_item["timestamp"]:
                # A concurrent write changed the row during this attempt.
                continue

            quote_fields = (
                "symbol",
                "asset_type",
                "price",
                "currency",
                "source",
            )
            if any(
                current[field] != validated_item[field]
                for field in quote_fields
            ):
                return "conflict"

            if current["fetched_at"] >= validated_item["fetched_at"]:
                return "unchanged"

        return "failed"

    def save_price(self, item):
        """Backward-compatible boolean wrapper around the detailed result."""
        return self.save_price_with_status(item) in self.WRITTEN_STATUSES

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
            raise ValueError("LatestPrices asset_id does not match requested key")

        return validated_item
