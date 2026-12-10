from decimal import Decimal

from .exceptions import MarketPriceError
from .models import Holding
from .pnl import unrealized_pnl
from .transactions import decimal_from, validate_currency_code


ZERO = Decimal("0")


def value_portfolio(
    holdings: dict[str, Holding],
    latest_prices: dict[str, object],
    currencies: dict[str, str] | None = None,
    portfolio_currency: str = "USD",
) -> dict[str, object]:
    validate_currency_code(portfolio_currency)
    asset_values: dict[str, Decimal] = {}
    remaining_cost_basis = ZERO
    unrealized_pnl_total = ZERO

    for asset_id, holding in holdings.items():
        if asset_id not in latest_prices:
            raise MarketPriceError(f"Missing latest price for {asset_id}")

        price_currency = (
            currencies.get(asset_id)
            if currencies is not None
            else portfolio_currency
        )
        if price_currency is None:
            raise MarketPriceError(f"Missing price currency for {asset_id}")
        validate_currency_code(price_currency)
        if price_currency != portfolio_currency:
            raise MarketPriceError(
                f"Currency mismatch for {asset_id}: "
                f"price {price_currency} != portfolio {portfolio_currency}"
            )
        if holding.currency != price_currency:
            raise MarketPriceError(
                f"Currency mismatch for {asset_id}: holding "
                f"{holding.currency} != price {price_currency}; "
                "currency conversion is unavailable"
            )

        price = decimal_from(latest_prices[asset_id], "latest_price")
        pnl, _ = unrealized_pnl(holding, price)
        unrealized_pnl_total += pnl
        market_value = holding.quantity * price
        asset_values[asset_id] = market_value
        remaining_cost_basis += holding.remaining_cost_basis

    total_asset_value = sum(asset_values.values(), ZERO)
    weights = (
        {
            asset_id: market_value / total_asset_value
            for asset_id, market_value in asset_values.items()
        }
        if total_asset_value != ZERO
        else {}
    )

    return {
        "currency": portfolio_currency,
        "asset_market_values": asset_values,
        "total_asset_market_value": total_asset_value,
        "remaining_cost_basis": remaining_cost_basis,
        "unrealized_pnl": unrealized_pnl_total,
        "asset_weights": weights,
    }
