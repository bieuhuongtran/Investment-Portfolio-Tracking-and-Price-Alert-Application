from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral
from typing import Literal

import numpy as np
import pandas as pd

from .transactions import validate_currency_code


AssetType = Literal["stock", "crypto"]
DataInterval = Literal["hourly", "daily"]
MissingDataPolicy = Literal["raise", "propagate"]


def _validate_positive_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class AssetPriceHistory:
    asset_id: str
    asset_type: AssetType
    interval: DataInterval
    currency: str
    prices: pd.Series


@dataclass(frozen=True)
class ReturnPanel:
    values: pd.DataFrame
    interval: DataInterval
    currency: str
    asset_types: dict[str, AssetType]


def _validate_index(index: pd.Index, name: str) -> None:
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError(f"{name} must use a DatetimeIndex")
    if index.tz is None or any(
        timestamp.utcoffset() is None
        or timestamp.utcoffset().total_seconds() != 0
        for timestamp in index
    ):
        raise ValueError(f"{name} timestamps must be timezone-aware UTC")
    if not index.is_monotonic_increasing:
        raise ValueError(f"{name} timestamps must be ordered")
    if index.has_duplicates:
        raise ValueError(f"{name} timestamps must be unique")


def _normalise_series(
    series: pd.Series,
    name: str,
    missing_data_policy: MissingDataPolicy,
    positive: bool,
) -> pd.Series:
    if not isinstance(series, pd.Series) or series.empty:
        raise ValueError(f"{name} must be a non-empty pandas Series")
    _validate_index(series.index, name)
    if missing_data_policy not in {"raise", "propagate"}:
        raise ValueError("missing_data_policy must be 'raise' or 'propagate'")
    if any(isinstance(value, (bool, np.bool_)) for value in series.dropna()):
        raise ValueError(f"{name} must contain numeric values, not booleans")

    values = pd.to_numeric(series, errors="raise").astype("float64")
    present = values.dropna().to_numpy()
    if not np.isfinite(present).all():
        raise ValueError(f"{name} must contain only finite values")
    if positive and (present <= 0).any():
        raise ValueError(f"{name} values must be positive")
    if missing_data_policy == "raise" and values.isna().any():
        raise ValueError(f"{name} contains missing observations")
    return values


def combine_price_histories(
    histories: list[AssetPriceHistory],
    missing_data_policy: MissingDataPolicy = "raise",
) -> pd.DataFrame:
    if not histories:
        raise ValueError("at least one asset history is required")
    intervals = {history.interval for history in histories}
    if len(intervals) != 1:
        raise ValueError("hourly and daily histories must not be mixed")
    if len({history.asset_id for history in histories}) != len(histories):
        raise ValueError("asset histories must have unique asset IDs")
    for history in histories:
        if not history.asset_id:
            raise ValueError("asset_id is required")
        if history.asset_type not in {"stock", "crypto"}:
            raise ValueError("asset_type must be 'stock' or 'crypto'")
        if history.interval not in {"hourly", "daily"}:
            raise ValueError("interval must be 'hourly' or 'daily'")
        validate_currency_code(history.currency)
    if len({history.currency for history in histories}) != 1:
        raise ValueError("price histories must use one currency; FX is unavailable")

    columns = {
        history.asset_id: _normalise_series(
            history.prices,
            f"prices for {history.asset_id}",
            missing_data_policy,
            positive=True,
        )
        for history in histories
    }
    frame = pd.concat(columns, axis=1).sort_index()
    if missing_data_policy == "raise" and frame.isna().any().any():
        raise ValueError("aligned price histories contain missing observations")
    return frame


def build_return_panel(
    histories: list[AssetPriceHistory],
    missing_data_policy: MissingDataPolicy = "raise",
) -> ReturnPanel:
    prices = combine_price_histories(histories, missing_data_policy)
    returns = prices.pct_change(fill_method=None).iloc[1:]
    return ReturnPanel(
        values=returns,
        interval=histories[0].interval,
        currency=histories[0].currency,
        asset_types={history.asset_id: history.asset_type for history in histories},
    )


def simple_returns(
    prices: pd.Series,
    missing_data_policy: MissingDataPolicy = "raise",
) -> pd.Series:
    values = _normalise_series(prices, "prices", missing_data_policy, positive=True)
    return values.pct_change(fill_method=None)


def log_returns(
    prices: pd.Series,
    missing_data_policy: MissingDataPolicy = "raise",
) -> pd.Series:
    values = _normalise_series(prices, "prices", missing_data_policy, positive=True)
    return np.log(values / values.shift(1))


def cumulative_return(returns: pd.Series) -> float:
    values = _normalise_series(returns, "returns", "propagate", positive=False).dropna()
    if values.empty or (values <= -1).any():
        raise ValueError("returns must contain values greater than -1")
    return float(np.prod(1.0 + values.to_numpy()) - 1.0)


def annualized_return(returns: pd.Series, periods_per_year: int) -> float:
    _validate_positive_integer(periods_per_year, "periods_per_year")
    values = _normalise_series(returns, "returns", "propagate", positive=False).dropna()
    if values.empty or (values <= -1).any():
        raise ValueError("returns must contain values greater than -1")
    growth = float(np.prod(1.0 + values.to_numpy()))
    if growth <= 0:
        raise ValueError("cumulative portfolio value must remain positive")
    return growth ** (periods_per_year / len(values)) - 1.0


def rolling_mean(returns: pd.Series, window: int) -> pd.Series:
    _validate_positive_integer(window, "window")
    values = _normalise_series(returns, "returns", "propagate", positive=False)
    return values.rolling(window=window, min_periods=window, center=False).mean()


def volatility(returns: pd.Series) -> float:
    values = _normalise_series(returns, "returns", "propagate", positive=False).dropna()
    if len(values) < 2:
        raise ValueError("at least two returns are required for sample volatility")
    return float(values.std(ddof=1))


def annualized_volatility(returns: pd.Series, periods_per_year: int) -> float:
    _validate_positive_integer(periods_per_year, "periods_per_year")
    return volatility(returns) * float(np.sqrt(periods_per_year))


def sharpe_ratio(
    returns: pd.Series,
    periods_per_year: int,
    annual_risk_free_rate: float = 0.0,
) -> float:
    _validate_positive_integer(periods_per_year, "periods_per_year")
    if (
        isinstance(annual_risk_free_rate, bool)
        or not isinstance(annual_risk_free_rate, (int, float, np.number))
        or not np.isfinite(annual_risk_free_rate)
        or annual_risk_free_rate <= -1
    ):
        raise ValueError("annual_risk_free_rate must be finite and greater than -1")
    values = _normalise_series(returns, "returns", "propagate", positive=False).dropna()
    if len(values) < 2:
        raise ValueError("at least two returns are required for the Sharpe ratio")
    period_rate = (1.0 + annual_risk_free_rate) ** (1.0 / periods_per_year) - 1.0
    excess = values - period_rate
    standard_deviation = float(values.std(ddof=1))
    if standard_deviation == 0:
        raise ValueError("Sharpe ratio is undefined for zero volatility")
    return float(excess.mean() / standard_deviation * np.sqrt(periods_per_year))


def maximum_drawdown(returns: pd.Series) -> float:
    values = _normalise_series(returns, "returns", "propagate", positive=False).dropna()
    if values.empty or (values <= -1).any():
        raise ValueError("returns must contain values greater than -1")
    equity = np.cumprod(1.0 + values.to_numpy())
    peaks = np.maximum.accumulate(np.concatenate(([1.0], equity)))[1:]
    return float(np.min(equity / peaks - 1.0))


def equity_curve(returns: pd.Series, initial_value: float = 1.0) -> pd.Series:
    if (
        isinstance(initial_value, bool)
        or not isinstance(initial_value, (int, float, np.number))
        or not np.isfinite(initial_value)
        or initial_value <= 0
    ):
        raise ValueError("initial_value must be finite and positive")
    values = _normalise_series(returns, "returns", "propagate", positive=False)
    present = values.dropna()
    if (present <= -1).any():
        raise ValueError("returns must be greater than -1")
    return (1.0 + values).cumprod(skipna=True) * initial_value


def portfolio_returns(
    asset_returns: pd.DataFrame,
    target_weights: pd.DataFrame,
    missing_data_policy: MissingDataPolicy = "raise",
) -> pd.Series:
    """Apply each timestamp's weights to the following return interval."""
    if not isinstance(asset_returns, pd.DataFrame) or asset_returns.empty:
        raise ValueError("asset_returns must be a non-empty DataFrame")
    if len(asset_returns) < 2:
        raise ValueError("at least two timestamps are required for portfolio returns")
    if not isinstance(target_weights, pd.DataFrame):
        raise ValueError("target_weights must be a DataFrame")
    _validate_index(asset_returns.index, "asset_returns")
    _validate_index(target_weights.index, "target_weights")
    if list(asset_returns.columns) != list(target_weights.columns):
        raise ValueError("target weight columns must match return columns in order")
    if missing_data_policy not in {"raise", "propagate"}:
        raise ValueError("missing_data_policy must be 'raise' or 'propagate'")

    returns = asset_returns.apply(
        lambda column: _normalise_series(
            column,
            f"returns for {column.name}",
            "propagate",
            positive=False,
        )
    )
    if missing_data_policy == "raise" and returns.iloc[1:].isna().any().any():
        raise ValueError("asset_returns contain missing observations")
    weights = target_weights.reindex(asset_returns.index).astype("float64")
    if weights.isna().any().any() or not np.isfinite(weights.to_numpy()).all():
        raise ValueError("target_weights must cover every return timestamp")
    if (weights < 0).any().any():
        raise ValueError("target_weights must not be negative")
    totals = weights.sum(axis=1).to_numpy()
    if not np.isclose(totals, 1.0, rtol=0.0, atol=1e-10).all():
        raise ValueError("target_weights must sum to 1 at each timestamp")

    lagged_weights = weights.shift(1)
    return (returns * lagged_weights).sum(axis=1, min_count=len(returns.columns))


def calculate_performance(
    history: AssetPriceHistory,
    *,
    periods_per_year: int,
    risk_free_rate: float = 0.0,
    lookback_window: int = 20,
    missing_data_policy: MissingDataPolicy = "raise",
) -> dict[str, object]:
    prices = combine_price_histories(
        [history],
        missing_data_policy=missing_data_policy,
    )[history.asset_id]
    returns = simple_returns(prices, missing_data_policy)
    log_series = log_returns(prices, missing_data_policy)
    valid_returns = returns.dropna()
    return {
        "asset_type": history.asset_type,
        "interval": history.interval,
        "currency": history.currency,
        "simple_returns": returns,
        "log_returns": log_series,
        "cumulative_return": cumulative_return(valid_returns),
        "annualized_return": annualized_return(valid_returns, periods_per_year),
        "rolling_mean": rolling_mean(returns, lookback_window),
        "volatility": volatility(valid_returns),
        "annualized_volatility": annualized_volatility(
            valid_returns,
            periods_per_year,
        ),
        "sharpe_ratio": sharpe_ratio(
            valid_returns,
            periods_per_year,
            risk_free_rate,
        ),
        "maximum_drawdown": maximum_drawdown(valid_returns),
        "equity_curve": equity_curve(returns),
    }
