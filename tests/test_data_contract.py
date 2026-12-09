import json

from decimal import Decimal
from datetime import datetime
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures/latest_prices.json"

def prices():
    return json.loads(FIXTURE.read_text())

def test_required_fields():
    required = {
        "asset_id", "symbol", "asset_type",
        "price", "currency", "timestamp",
        "fetched_at", "source"
    }

    for item in prices():
        assert required.issubset(item)

def test_positive_price():
    for item in prices():
        price = Decimal(item["price"])
        assert price.is_finite()
        assert price > 0

def test_currency():
    for item in prices():
        assert item["currency"] == "USD"

def test_asset_type():
    for item in prices():
        assert item["asset_type"] in {"stock", "crypto"}

def test_asset_id():
    for item in prices():
        assert item["asset_id"] == (
            f"{item['asset_type']}:{item['symbol']}"
        )

def test_timestamp():
    for item in prices():
        for key in ("timestamp", "fetched_at"):
            assert item[key].endswith("Z")
            dt = datetime.fromisoformat(item[key])
            assert dt.utcoffset().total_seconds() == 0

def test_fixture_source():
    for item in prices():
        assert item["source"] == "fixture"
