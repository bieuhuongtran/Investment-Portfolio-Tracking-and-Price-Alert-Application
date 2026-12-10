from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import exp, pi, sqrt

import numpy as np
import pandas as pd
import pytest

from backend.portfolio.risk import (
    backtest_var,
    calculate_risk_metrics,
    historical_expected_shortfall,
    historical_var,
    kupiec_proportion_of_failures,
    monetary_risk_amount,
    parametric_expected_shortfall,
    parametric_var,
    rolling_historical_var,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def returns(values):
    index = pd.DatetimeIndex(
        [START + timedelta(days=offset) for offset in range(len(values))]
    )
    return pd.Series(values, index=index, dtype="float64")


def test_historical_var_and_expected_shortfall_match_fixture():
    sample = returns([0.1, -0.1, 0.05, -0.05])

    assert historical_var(sample, confidence=0.8) == pytest.approx(0.07)
    assert historical_expected_shortfall(sample, confidence=0.8) == pytest.approx(
        0.1
    )


def test_horizon_var_uses_compounded_historical_returns():
    sample = returns([0.1, -0.1, 0.05, -0.05])

    assert historical_var(sample, confidence=0.5, horizon=2) == pytest.approx(0.01)
    assert historical_expected_shortfall(
        sample,
        confidence=0.5,
        horizon=2,
    ) == pytest.approx(0.0325)


def test_parametric_var_and_es_use_normal_loss_assumption():
    sample = returns([0.1, -0.1, 0.05, -0.05])
    z = 0.8416212335729143
    sample_std = sqrt(0.025 / 3)
    expected_var = z * sample_std
    expected_es = sample_std * exp(-(z**2) / 2) / sqrt(2 * pi) / 0.2

    assert parametric_var(sample, confidence=0.8) == pytest.approx(expected_var)
    assert parametric_expected_shortfall(
        sample,
        confidence=0.8,
    ) == pytest.approx(expected_es)


@pytest.mark.parametrize("confidence", [0, 1, -0.1, 1.1, np.nan, np.inf, True])
def test_invalid_confidence_is_rejected(confidence):
    with pytest.raises(ValueError, match="confidence"):
        historical_var(returns([0.01, -0.01]), confidence=confidence)


def test_insufficient_observations_and_zero_volatility_are_rejected():
    with pytest.raises(ValueError, match="insufficient"):
        historical_var(returns([0.01, -0.01]), horizon=3)
    with pytest.raises(ValueError, match="zero volatility"):
        parametric_expected_shortfall(returns([0.01, 0.01, 0.01]))


def test_rolling_var_uses_only_returns_before_forecast_timestamp():
    sample = returns([0.1, -0.1, 0, 0.05, -0.05])

    forecasts = rolling_historical_var(
        sample,
        lookback_window=3,
        confidence=0.5,
    )

    assert forecasts.iloc[:3].isna().all()
    assert forecasts.iloc[3] == pytest.approx(0)
    assert forecasts.iloc[4] == pytest.approx(0)


def test_var_backtest_reports_exceptions_and_kupiec_coverage():
    sample = returns([0.1, -0.1, 0, 0.05, -0.05, 0.02])
    forecasts = rolling_historical_var(
        sample,
        lookback_window=3,
        confidence=0.5,
    )

    result = backtest_var(sample, forecasts, confidence=0.5)

    assert result["observations"]["exception"].to_list() == [False, True, False]
    assert result["exceptions"] == 1
    assert result["coverage_test"]["observations"] == 3
    assert 0 <= result["coverage_test"]["p_value"] <= 1


def test_kupiec_test_handles_zero_exceptions_and_invalid_counts():
    result = kupiec_proportion_of_failures(
        exceptions=0,
        observations=20,
        confidence=0.95,
    )
    assert result["lr_statistic"] > 0
    assert 0 <= result["p_value"] <= 1

    with pytest.raises(ValueError, match="between 0"):
        kupiec_proportion_of_failures(21, 20)


def test_monetary_var_uses_decimal_value_and_explicit_currency():
    amount = monetary_risk_amount(0.07, Decimal("1000"), "USD")
    assert amount == Decimal("70.00")

    metrics = calculate_risk_metrics(
        returns([0.1, -0.1, 0.05, -0.05]),
        Decimal("1000"),
        "USD",
        confidence=0.8,
    )
    assert metrics["historical_var_percent"] == pytest.approx(7)
    assert metrics["historical_var_amount"] == Decimal("70.00")
    assert metrics["currency"] == "USD"
