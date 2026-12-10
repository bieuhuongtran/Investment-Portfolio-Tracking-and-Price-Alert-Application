from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from backend.portfolio.performance import (
    AssetPriceHistory,
    annualized_volatility,
    calculate_performance,
    combine_price_histories,
    equity_curve,
    log_returns,
    maximum_drawdown,
    portfolio_returns,
    simple_returns,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def series(values, hours=24):
    index = pd.DatetimeIndex(
        [START + timedelta(hours=hours * offset) for offset in range(len(values))]
    )
    return pd.Series(values, index=index, dtype="float64")


def test_performance_metrics_match_independent_fixture_calculations():
    history = AssetPriceHistory(
        asset_id="stock:ABC",
        asset_type="stock",
        interval="daily",
        currency="USD",
        prices=series([100, 110, 99, 108.9]),
    )

    metrics = calculate_performance(
        history,
        periods_per_year=3,
        risk_free_rate=0,
        lookback_window=2,
    )

    assert metrics["asset_type"] == "stock"
    assert metrics["interval"] == "daily"
    assert metrics["currency"] == "USD"
    assert metrics["cumulative_return"] == pytest.approx(0.089)
    assert metrics["annualized_return"] == pytest.approx(0.089)
    assert metrics["volatility"] == pytest.approx(np.sqrt(1 / 75))
    assert metrics["annualized_volatility"] == pytest.approx(0.2)
    assert metrics["sharpe_ratio"] == pytest.approx(0.5)
    assert metrics["maximum_drawdown"] == pytest.approx(-0.1)
    assert metrics["rolling_mean"].iloc[2] == pytest.approx(0)
    assert metrics["rolling_mean"].iloc[3] == pytest.approx(0)
    assert metrics["equity_curve"].iloc[-1] == pytest.approx(1.089)


def test_simple_and_log_returns_do_not_fill_missing_prices():
    prices = series([100, 110, 99, 108.9])

    simple = simple_returns(prices)
    logarithmic = log_returns(prices)

    assert simple.iloc[1:].to_list() == pytest.approx([0.1, -0.1, 0.1])
    assert logarithmic.iloc[1:].to_list() == pytest.approx(
        [np.log(1.1), np.log(0.9), np.log(1.1)]
    )


def test_missing_observations_raise_or_propagate_without_bridging_gap():
    prices = series([100, np.nan, 121, 133.1])

    with pytest.raises(ValueError, match="missing"):
        simple_returns(prices)

    returns = simple_returns(prices, missing_data_policy="propagate")
    assert returns.iloc[1:3].isna().all()
    assert returns.iloc[3] == pytest.approx(0.1)


def test_history_combination_rejects_mixed_intervals_and_currencies():
    prices = series([100, 101])
    hourly = AssetPriceHistory("crypto:BTC", "crypto", "hourly", "USD", prices)
    daily = AssetPriceHistory("stock:ABC", "stock", "daily", "USD", prices)
    euro = AssetPriceHistory("stock:XYZ", "stock", "hourly", "EUR", prices)

    with pytest.raises(ValueError, match="must not be mixed"):
        combine_price_histories([hourly, daily])
    with pytest.raises(ValueError, match="one currency"):
        combine_price_histories([hourly, euro])


def test_price_series_must_have_utc_ordered_unique_timestamps():
    naive = pd.Series(
        [10.0, 11.0],
        index=pd.date_range("2026-01-01", periods=2, freq="D"),
    )
    with pytest.raises(ValueError, match="timezone-aware UTC"):
        simple_returns(naive)


def test_portfolio_returns_apply_previous_timestamp_weights():
    index = pd.DatetimeIndex(
        [START + timedelta(days=offset) for offset in range(3)]
    )
    asset_returns = pd.DataFrame(
        {
            "stock:A": [np.nan, 0.1, -0.1],
            "stock:B": [np.nan, -0.1, 0.1],
        },
        index=index,
    )
    weights = pd.DataFrame(
        {
            "stock:A": [0.5, 0.8, 0.2],
            "stock:B": [0.5, 0.2, 0.8],
        },
        index=index,
    )

    result = portfolio_returns(asset_returns, weights)

    assert np.isnan(result.iloc[0])
    assert result.iloc[1] == pytest.approx(0)
    assert result.iloc[2] == pytest.approx(-0.06)


def test_invalid_or_incomplete_portfolio_weights_are_rejected():
    index = pd.DatetimeIndex(
        [START + timedelta(days=offset) for offset in range(2)]
    )
    returns = pd.DataFrame({"stock:A": [np.nan, 0.1]}, index=index)
    weights = pd.DataFrame({"stock:A": [0.5, 0.5]}, index=index)

    with pytest.raises(ValueError, match="sum to 1"):
        portfolio_returns(returns, weights)

    weights.iloc[0, 0] = 1.0
    with pytest.raises(ValueError, match="sum to 1"):
        portfolio_returns(returns, weights)


def test_equity_curve_and_drawdown_include_initial_equity_peak():
    returns = series([0.1, -0.1, 0.1])
    assert equity_curve(returns, initial_value=100).to_list() == pytest.approx(
        [110, 99, 108.9]
    )
    assert maximum_drawdown(returns) == pytest.approx(-0.1)


def test_annualized_volatility_rejects_insufficient_observations():
    one_return = pd.Series(
        [0.1],
        index=pd.DatetimeIndex([START]),
    )
    with pytest.raises(ValueError, match="at least two"):
        annualized_volatility(one_return, periods_per_year=252)
