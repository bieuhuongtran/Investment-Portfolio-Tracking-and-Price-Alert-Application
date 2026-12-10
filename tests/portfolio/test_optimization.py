from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from backend.portfolio.optimization import (
    OptimizationError,
    chronological_split,
    efficient_frontier,
    equal_weight_baseline,
    evaluate_out_of_sample,
    maximum_sharpe_portfolio,
    minimum_variance_portfolio,
    save_efficient_frontier_plot,
    target_return_portfolio,
    validate_covariance_matrix,
)
from backend.portfolio.performance import AssetPriceHistory, build_return_panel


START = datetime(2026, 1, 1, tzinfo=timezone.utc)

A_RETURNS = [
    0.02, 0.04, -0.01, 0.03, 0.00, 0.05,
    0.01, 0.03, 0.02, 0.04, -0.02, 0.03,
]
B_RETURNS = [
    0.01, 0.02, 0.00, 0.01, 0.015, 0.025,
    0.005, 0.015, 0.01, 0.02, -0.005, 0.01,
]


def build_panel():
    histories = []
    for asset_id, asset_type, returns in [
        ("stock:AAA", "stock", A_RETURNS),
        ("crypto:BTC", "crypto", B_RETURNS),
    ]:
        prices = [100.0]
        for value in returns:
            prices.append(prices[-1] * (1 + value))
        index = pd.DatetimeIndex(
            [START + timedelta(days=offset) for offset in range(len(prices))]
        )
        histories.append(
            AssetPriceHistory(
                asset_id=asset_id,
                asset_type=asset_type,
                interval="daily",
                currency="USD",
                prices=pd.Series(prices, index=index),
            )
        )
    return build_return_panel(histories)


def test_equal_weight_minimum_variance_and_max_sharpe_constraints():
    panel = build_panel()
    equal = equal_weight_baseline(panel, periods_per_year=252)
    minimum = minimum_variance_portfolio(
        panel,
        periods_per_year=252,
        minimum_weight=0.1,
        maximum_weight=0.8,
    )
    maximum = maximum_sharpe_portfolio(
        panel,
        periods_per_year=252,
        risk_free_rate=0.02,
        minimum_weight=0.1,
        maximum_weight=0.8,
    )

    assert equal.weights.to_list() == pytest.approx([0.5, 0.5])
    for result in (minimum, maximum):
        assert result.weights.sum() == pytest.approx(1)
        assert (result.weights >= 0.1 - 1e-8).all()
        assert (result.weights <= 0.8 + 1e-8).all()
        assert result.execution_time_seconds >= 0
        assert result.solver_status
    assert minimum.annualized_volatility <= equal.annualized_volatility + 1e-8


def test_target_return_and_efficient_frontier_are_feasible():
    panel = build_panel()
    baseline = equal_weight_baseline(panel, periods_per_year=252)
    target = target_return_portfolio(
        panel,
        periods_per_year=252,
        target_return_value=baseline.expected_annual_return,
    )
    frontier = efficient_frontier(panel, periods_per_year=252, points=5)

    assert target.expected_annual_return == pytest.approx(
        baseline.expected_annual_return,
        abs=1e-7,
    )
    assert len(frontier) == 5
    assert [
        item.expected_annual_return for item in frontier
    ] == sorted(item.expected_annual_return for item in frontier)


def test_infeasible_target_and_weight_bounds_raise():
    panel = build_panel()
    with pytest.raises(OptimizationError, match="infeasible"):
        target_return_portfolio(
            panel,
            periods_per_year=252,
            target_return_value=10.0,
        )
    with pytest.raises(OptimizationError, match="infeasible"):
        minimum_variance_portfolio(
            panel,
            periods_per_year=252,
            minimum_weight=0.6,
            maximum_weight=0.8,
        )


@pytest.mark.parametrize(
    ("matrix", "message"),
    [
        (np.ones((2, 3)), "square"),
        (np.array([[1.0, 0.5], [0.2, 1.0]]), "symmetric"),
        (np.array([[1.0, 2.0], [2.0, 1.0]]), "positive semidefinite"),
        (np.array([[1.0, 1.0], [1.0, 1.0]]), "singular"),
        (np.array([[1.0, np.nan], [np.nan, 1.0]]), "finite"),
    ],
)
def test_invalid_covariance_matrices_are_rejected(matrix, message):
    with pytest.raises(OptimizationError, match=message):
        validate_covariance_matrix(matrix)


def test_psd_singular_covariance_is_reported_without_regularization():
    matrix = validate_covariance_matrix(
        np.array([[1.0, 1.0], [1.0, 1.0]]),
        require_nonsingular=False,
    )
    assert np.linalg.eigvalsh(matrix)[0] == pytest.approx(0)


def test_train_test_split_is_chronological_and_evaluation_is_out_of_sample():
    panel = build_panel()
    train, test = chronological_split(panel, train_fraction=0.67)
    assert train.values.index.max() < test.values.index.min()

    result = evaluate_out_of_sample(
        train,
        test,
        periods_per_year=252,
        risk_free_rate=0.01,
        transaction_cost_bps=10,
    )

    assert set(result.metrics.index) == {
        "equal_weight",
        "minimum_variance",
        "maximum_sharpe",
    }
    assert result.metrics["currency"].eq("USD").all()
    assert result.metrics["transaction_cost_bps"].eq(10).all()
    assert all(len(values) == len(test.values) for values in result.net_returns.values())
    assert result.metrics["solver_execution_time_seconds"].ge(0).all()


def test_efficient_frontier_chart_is_saved(tmp_path):
    frontier = efficient_frontier(build_panel(), periods_per_year=252, points=4)
    output = tmp_path / "frontier.png"
    save_efficient_frontier_plot(frontier, output)
    assert output.exists()
    assert output.stat().st_size > 0


def test_covariance_singular_return_panel_is_not_silently_regularized():
    returns = np.asarray(A_RETURNS, dtype="float64")
    prices_a = [100.0]
    prices_b = [200.0]
    for value in returns:
        prices_a.append(prices_a[-1] * (1 + value))
        prices_b.append(prices_b[-1] * (1 + value))
    index = pd.DatetimeIndex(
        [START + timedelta(days=offset) for offset in range(len(prices_a))]
    )
    panel = build_return_panel(
        [
            AssetPriceHistory(
                "stock:A",
                "stock",
                "daily",
                "USD",
                pd.Series(prices_a, index=index),
            ),
            AssetPriceHistory(
                "stock:B",
                "stock",
                "daily",
                "USD",
                pd.Series(prices_b, index=index),
            ),
        ]
    )

    with pytest.raises(OptimizationError, match="singular"):
        minimum_variance_portfolio(panel, periods_per_year=252)
