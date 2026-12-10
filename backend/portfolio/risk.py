from __future__ import annotations

from decimal import Decimal
from numbers import Integral, Real

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

from .performance import _normalise_series
from .transactions import decimal_from, validate_currency_code


def _validate_confidence(confidence: float) -> None:
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, Real)
        or not np.isfinite(confidence)
        or not 0 < confidence < 1
    ):
        raise ValueError("confidence must be finite and strictly between 0 and 1")


def _validate_positive_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def _validated_returns(returns: pd.Series) -> pd.Series:
    values = _normalise_series(
        returns,
        "returns",
        missing_data_policy="raise",
        positive=False,
    )
    if len(values) < 2:
        raise ValueError("at least two observations are required")
    if (values <= -1).any():
        raise ValueError("returns must be greater than -1")
    return values


def _horizon_losses(returns: pd.Series, horizon: int) -> np.ndarray:
    _validate_positive_integer(horizon, "horizon")
    if len(returns) < horizon:
        raise ValueError("insufficient observations for the requested horizon")
    growth = (1.0 + returns).rolling(horizon).apply(np.prod, raw=True).dropna()
    return 1.0 - growth.to_numpy()


def historical_var(
    returns: pd.Series,
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    _validate_confidence(confidence)
    values = _validated_returns(returns)
    losses = _horizon_losses(values, horizon)
    return float(np.quantile(losses, confidence, method="linear"))


def historical_expected_shortfall(
    returns: pd.Series,
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    _validate_confidence(confidence)
    values = _validated_returns(returns)
    losses = _horizon_losses(values, horizon)
    threshold = float(np.quantile(losses, confidence, method="linear"))
    tail = losses[losses >= threshold]
    return float(tail.mean())


def parametric_var(
    returns: pd.Series,
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    """Estimate loss VaR assuming normal, independent period returns."""
    _validate_confidence(confidence)
    _validate_positive_integer(horizon, "horizon")
    values = _validated_returns(returns)
    losses = -values.to_numpy()
    mean_horizon = float(losses.mean()) * horizon
    standard_deviation = float(losses.std(ddof=1)) * float(np.sqrt(horizon))
    return float(mean_horizon + norm.ppf(confidence) * standard_deviation)


def parametric_expected_shortfall(
    returns: pd.Series,
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    """Estimate normal-tail expected loss with independent horizon scaling."""
    _validate_confidence(confidence)
    _validate_positive_integer(horizon, "horizon")
    values = _validated_returns(returns)
    losses = -values.to_numpy()
    mean_horizon = float(losses.mean()) * horizon
    standard_deviation = float(losses.std(ddof=1)) * float(np.sqrt(horizon))
    if standard_deviation == 0:
        raise ValueError("parametric expected shortfall is undefined at zero volatility")
    z_score = float(norm.ppf(confidence))
    return float(
        mean_horizon
        + standard_deviation * norm.pdf(z_score) / (1.0 - confidence)
    )


def rolling_historical_var(
    returns: pd.Series,
    lookback_window: int,
    confidence: float = 0.95,
    horizon: int = 1,
) -> pd.Series:
    _validate_confidence(confidence)
    _validate_positive_integer(lookback_window, "lookback_window")
    _validate_positive_integer(horizon, "horizon")
    values = _validated_returns(returns)
    minimum_history = lookback_window + horizon - 1
    if len(values) <= minimum_history:
        raise ValueError("insufficient observations for a rolling VaR forecast")

    forecasts = pd.Series(np.nan, index=values.index, dtype="float64")
    for position in range(minimum_history, len(values)):
        history = values.iloc[position - minimum_history : position]
        forecasts.iloc[position] = historical_var(
            history,
            confidence=confidence,
            horizon=horizon,
        )
    return forecasts


def kupiec_proportion_of_failures(
    exceptions: int,
    observations: int,
    confidence: float = 0.95,
) -> dict[str, float | int]:
    _validate_confidence(confidence)
    _validate_positive_integer(observations, "observations")
    if (
        isinstance(exceptions, bool)
        or not isinstance(exceptions, (int, np.integer))
        or not 0 <= exceptions <= observations
    ):
        raise ValueError("exceptions must be an integer between 0 and observations")

    expected_probability = 1.0 - confidence
    observed_probability = exceptions / observations

    def log_likelihood(probability: float) -> float:
        value = 0.0
        if exceptions:
            if probability == 0:
                return float("-inf")
            value += exceptions * np.log(probability)
        non_exceptions = observations - exceptions
        if non_exceptions:
            if probability == 1:
                return float("-inf")
            value += non_exceptions * np.log1p(-probability)
        return float(value)

    null_likelihood = log_likelihood(expected_probability)
    observed_likelihood = log_likelihood(observed_probability)
    statistic = max(0.0, -2.0 * (null_likelihood - observed_likelihood))
    return {
        "exceptions": int(exceptions),
        "observations": int(observations),
        "lr_statistic": statistic,
        "p_value": float(chi2.sf(statistic, df=1)),
    }


def backtest_var(
    returns: pd.Series,
    forecasts: pd.Series,
    confidence: float = 0.95,
) -> dict[str, object]:
    _validate_confidence(confidence)
    values = _validated_returns(returns)
    forecast_values = _normalise_series(
        forecasts,
        "VaR forecasts",
        missing_data_policy="propagate",
        positive=False,
    ).reindex(values.index)
    aligned = pd.DataFrame(
        {
            "return": values,
            "var_forecast": forecast_values,
        }
    ).dropna()
    if aligned.empty:
        raise ValueError("no aligned VaR forecasts to backtest")

    aligned["realized_loss"] = -aligned["return"]
    aligned["exception"] = aligned["realized_loss"] > aligned["var_forecast"]
    exception_count = int(aligned["exception"].sum())
    coverage = kupiec_proportion_of_failures(
        exception_count,
        len(aligned),
        confidence,
    )
    return {
        "observations": aligned,
        "exceptions": exception_count,
        "coverage_test": coverage,
    }


def monetary_risk_amount(
    risk_fraction: float,
    portfolio_value: Decimal,
    currency: str,
) -> Decimal:
    """Convert a float64 risk fraction to Decimal without binary tail noise."""
    if (
        isinstance(risk_fraction, bool)
        or not isinstance(risk_fraction, Real)
        or not np.isfinite(risk_fraction)
    ):
        raise ValueError("risk_fraction must be finite")
    validate_currency_code(currency)
    value = decimal_from(portfolio_value, "portfolio_value")
    if value <= 0:
        raise ValueError("portfolio_value must be positive")
    return value * Decimal(format(risk_fraction, ".15g"))


def calculate_risk_metrics(
    returns: pd.Series,
    portfolio_value: Decimal,
    currency: str,
    confidence: float = 0.95,
    horizon: int = 1,
) -> dict[str, object]:
    validate_currency_code(currency)
    value = decimal_from(portfolio_value, "portfolio_value")
    if value <= 0:
        raise ValueError("portfolio_value must be positive")
    historical = historical_var(returns, confidence, horizon)
    historical_es = historical_expected_shortfall(returns, confidence, horizon)
    parametric = parametric_var(returns, confidence, horizon)
    parametric_es = parametric_expected_shortfall(returns, confidence, horizon)
    return {
        "confidence": confidence,
        "horizon": horizon,
        "currency": currency,
        "historical_var_fraction": historical,
        "historical_var_percent": historical * 100.0,
        "historical_var_amount": monetary_risk_amount(
            historical,
            value,
            currency,
        ),
        "historical_expected_shortfall_fraction": historical_es,
        "historical_expected_shortfall_amount": monetary_risk_amount(
            historical_es,
            value,
            currency,
        ),
        "parametric_var_fraction": parametric,
        "parametric_var_percent": parametric * 100.0,
        "parametric_var_amount": monetary_risk_amount(
            parametric,
            value,
            currency,
        ),
        "parametric_expected_shortfall_fraction": parametric_es,
        "parametric_expected_shortfall_amount": monetary_risk_amount(
            parametric_es,
            value,
            currency,
        ),
    }
