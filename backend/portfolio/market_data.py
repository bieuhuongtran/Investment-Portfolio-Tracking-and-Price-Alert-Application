from decimal import Decimal
from typing import Protocol


class MarketDataProvider(Protocol):
    def get_latest_price(self, asset_id: str) -> tuple[Decimal, str, object]:
        ...

    def get_historical_prices(
        self,
        asset_id: str,
        start: object,
        end: object,
        interval: str,
    ) -> list[object]:
        ...


class InMemoryLatestPriceProvider:
    def __init__(self, prices: dict[str, tuple[Decimal, str, object]]) -> None:
        self.prices = prices

    def get_latest_price(self, asset_id: str) -> tuple[Decimal, str, object]:
        if asset_id not in self.prices:
            raise KeyError(asset_id)
        return self.prices[asset_id]

    def get_historical_prices(
        self,
        asset_id: str,
        start: object,
        end: object,
        interval: str,
    ) -> list[object]:
        raise NotImplementedError("Historical prices require the TV2 adapter")
