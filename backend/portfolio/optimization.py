from __future__ import annotations

from dataclasses import dataclass
from numbers import Integral, Real
from pathlib import Path
from time import perf_counter
from typing import Literal

import numpy as np
import pandas as pd
from scipy.optimize import linprog, minimize

from .performance import (
    ReturnPanel,
    annualized_return,
    annualized_volatility,
    maximum_drawdown,
    sharpe_ratio,
)
from .transactions import validate_currency_code


OptimizationMethod = Literal[
    "equal_weight",
    "minimum_variance",
    "maximum_sharpe",
    "target_return",
]


class OptimizationError(ValueError):
    pass


@dataclass(frozen=True)
class OptimizationResult:
    method: str
    weights: pd.Series
    expected_annual_return: float
    annualized_volatility: float
    sharpe_ratio: float
    solver_status: str
    execution_time_seconds: float


@dataclass(frozen=True)
class OutOfSampleResult:
    metrics: pd.DataFrame
    net_returns: dict[str, pd.Series]
    weights: dict[str, pd.Series]


def validate_covariance_matrix(
    covariance: np.ndarray | pd.DataFrame,
    *,
    require_nonsingular: bool = True,
) -> np.ndarray:
    try:
        matrix = np.asarray(covariance, dtype="float64")
    except (TypeError, ValueError) as error:
        raise OptimizationError("covariance matrix must be numeric") from error
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or not matrix.size:
        raise OptimizationError("covariance matrix must be a non-empty square matrix")
    if not np.isfinite(matrix).all():
        raise OptimizationError("covariance matrix must contain only finite values")
    if not np.allclose(matrix, matrix.T, rtol=0.0, atol=1e-12):
        raise OptimizationError("covariance matrix must be symmetric")

    eigenvalues = np.linalg.eigvalsh(matrix)
    tolerance = max(1e-12, float(np.max(np.abs(eigenvalues))) * 1e-10)
    if eigenvalues[0] < -tolerance:
        raise OptimizationError("covariance matrix must be positive semidefinite")
    if require_nonsingular and eigenvalues[0] <= tolerance:
        raise OptimizationError(
            "covariance matrix is singular or near-singular; no regularization applied"
        )
    return matrix


def _validate_weights_bounds(
    asset_count: int,
    minimum_weight: float,
    maximum_weight: float,
) -> list[tuple[float, float]]:
    if (
        isinstance(minimum_weight, bool)
        or isinstance(maximum_weight, bool)
        or not isinstance(minimum_weight, Real)
        or not isinstance(maximum_weight, Real)
        or not np.isfinite(minimum_weight)
        or not np.isfinite(maximum_weight)
        or minimum_weight < 0
        or maximum_weight > 1
        or minimum_weight > maximum_weight
        or asset_count * minimum_weight > 1 + 1e-12
        or asset_count * maximum_weight < 1 - 1e-12
    ):
        raise OptimizationError("weight bounds are invalid or infeasible")
    return [(minimum_weight, maximum_weight)] * asset_count


def _validate_risk_free_rate(risk_free_rate: float) -> None:
    if (
        isinstance(risk_free_rate, bool)
        or not isinstance(risk_free_rate, Real)
        or not np.isfinite(risk_free_rate)
        or risk_free_rate <= -1
    ):
        raise OptimizationError("risk_free_rate must be finite and greater than -1")


def _validate_panel(
    panel: ReturnPanel,
    periods_per_year: int,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    if panel.interval not in {"hourly", "daily"}:
        raise OptimizationError("return panel interval must be hourly or daily")
    validate_currency_code(panel.currency)
    if (
        isinstance(periods_per_year, bool)
        or not isinstance(periods_per_year, Integral)
        or periods_per_year <= 0
    ):
        raise OptimizationError("periods_per_year must be a positive integer")
    frame = panel.values
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise OptimizationError("return panel must contain observations")
    if len(frame.columns) < 2:
        raise OptimizationError("at least two assets are required")
    if frame.columns.has_duplicates:
        raise OptimizationError("asset columns must be unique")
    if set(frame.columns) != set(panel.asset_types):
        raise OptimizationError("asset type metadata must match return columns")
    if any(value not in {"stock", "crypto"} for value in panel.asset_types.values()):
        raise OptimizationError("asset types must be stock or crypto")
    if (
        not isinstance(frame.index, pd.DatetimeIndex)
        or frame.index.tz is None
        or not frame.index.is_monotonic_increasing
        or frame.index.has_duplicates
    ):
        raise OptimizationError("returns require an ordered unique timezone-aware index")
    if any(
        timestamp.utcoffset() is None
        or timestamp.utcoffset().total_seconds() != 0
        for timestamp in frame.index
    ):
        raise OptimizationError("return timestamps must be UTC")

    try:
        values = frame.astype("float64")
    except (TypeError, ValueError) as error:
        raise OptimizationError("returns must be numeric") from error
    array = values.to_numpy()
    if not np.isfinite(array).all():
        raise OptimizationError("returns must not contain NaN or Infinity")
    if (array <= -1).any():
        raise OptimizationError("simple returns must be greater than -1")
    if len(values) <= len(frame.columns):
        raise OptimizationError("insufficient observations for a full-rank covariance")

    expected_returns = values.mean(axis=0).to_numpy() * periods_per_year
    covariance = values.cov().to_numpy() * periods_per_year
    covariance = validate_covariance_matrix(covariance)
    if (np.diag(covariance) <= 1e-12).any():
        raise OptimizationError("assets with near-zero variance cannot be optimized")
    return values, expected_returns, covariance, np.ones(len(frame.columns))


def _result(
    method: str,
    weights: np.ndarray,
    names: pd.Index,
    expected_returns: np.ndarray,
    covariance: np.ndarray,
    risk_free_rate: float,
    status: str,
    elapsed: float,
) -> OptimizationResult:
    variance = float(weights @ covariance @ weights)
    if not np.isfinite(variance) or variance <= 0:
        raise OptimizationError("solution has non-positive portfolio variance")
    portfolio_return = float(weights @ expected_returns)
    portfolio_volatility = float(np.sqrt(variance))
    sharpe = (portfolio_return - risk_free_rate) / portfolio_volatility
    return OptimizationResult(
        method=method,
        weights=pd.Series(weights, index=names, dtype="float64"),
        expected_annual_return=portfolio_return,
        annualized_volatility=portfolio_volatility,
        sharpe_ratio=float(sharpe),
        solver_status=status,
        execution_time_seconds=elapsed,
    )


def _validate_solution(
    weights: np.ndarray,
    bounds: list[tuple[float, float]],
    expected_returns: np.ndarray,
    target_return_value: float | None = None,
) -> None:
    if not np.isfinite(weights).all():
        raise OptimizationError("solver returned non-finite weights")
    if abs(float(weights.sum()) - 1.0) > 1e-7:
        raise OptimizationError("solver failed the sum-to-one constraint")
    for weight, (minimum, maximum) in zip(weights, bounds):
        if weight < minimum - 1e-7 or weight > maximum + 1e-7:
            raise OptimizationError("solver failed a weight-bound constraint")
    if target_return_value is not None:
        actual = float(weights @ expected_returns)
        if abs(actual - target_return_value) > 1e-7:
            raise OptimizationError("solver failed the target-return constraint")


def _run_solver(
    method: str,
    panel: ReturnPanel,
    periods_per_year: int,
    risk_free_rate: float,
    minimum_weight: float,
    maximum_weight: float,
    target_return_value: float | None = None,
) -> OptimizationResult:
    values, expected, covariance, _ = _validate_panel(panel, periods_per_year)
    _validate_risk_free_rate(risk_free_rate)
    bounds = _validate_weights_bounds(
        len(values.columns),
        minimum_weight,
        maximum_weight,
    )
    equal_weights = np.full(len(values.columns), 1.0 / len(values.columns))
    if any(
        weight < lower - 1e-12 or weight > upper + 1e-12
        for weight, (lower, upper) in zip(equal_weights, bounds)
    ):
        equal_weights = np.array(
            [
                (lower + upper) / 2
                for lower, upper in bounds
            ],
            dtype="float64",
        )
        equal_weights /= equal_weights.sum()

    constraints = [
        {
            "type": "eq",
            "fun": lambda weights: float(weights.sum() - 1.0),
            "jac": lambda weights: np.ones_like(weights),
        }
    ]
    if target_return_value is not None:
        feasible = _feasible_return_range(expected, bounds)
        if not feasible[0] - 1e-9 <= target_return_value <= feasible[1] + 1e-9:
            raise OptimizationError(
                f"target return is infeasible; feasible range is {feasible}"
            )
        constraints.append(
            {
                "type": "eq",
                "fun": lambda weights: float(weights @ expected - target_return_value),
                "jac": lambda weights: expected,
            }
        )

    if method == "minimum_variance" or method == "target_return":
        objective = lambda weights: float(weights @ covariance @ weights)
    elif method == "maximum_sharpe":
        def objective(weights: np.ndarray) -> float:
            variance = float(weights @ covariance @ weights)
            if variance <= 0:
                return float("inf")
            return -float((weights @ expected - risk_free_rate) / np.sqrt(variance))
    else:
        raise OptimizationError(f"unknown optimization method: {method}")

    started = perf_counter()
    solution = minimize(
        objective,
        equal_weights,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000, "disp": False},
    )
    elapsed = perf_counter() - started
    if not solution.success:
        raise OptimizationError(
            f"{method} solver failed ({solution.status}): {solution.message}"
        )
    _validate_solution(
        solution.x,
        bounds,
        expected,
        target_return_value,
    )
    return _result(
        method,
        solution.x,
        values.columns,
        expected,
        covariance,
        risk_free_rate,
        str(solution.message),
        elapsed,
    )


def _feasible_return_range(
    expected_returns: np.ndarray,
    bounds: list[tuple[float, float]],
) -> tuple[float, float]:
    constraint = np.ones((1, len(expected_returns)))
    minimum = linprog(
        expected_returns,
        A_eq=constraint,
        b_eq=[1.0],
        bounds=bounds,
        method="highs",
    )
    maximum = linprog(
        -expected_returns,
        A_eq=constraint,
        b_eq=[1.0],
        bounds=bounds,
        method="highs",
    )
    if not minimum.success or not maximum.success:
        raise OptimizationError("could not determine feasible return range")
    return float(minimum.fun), float(-maximum.fun)


def equal_weight_baseline(
    panel: ReturnPanel,
    periods_per_year: int,
    risk_free_rate: float = 0.0,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> OptimizationResult:
    _validate_risk_free_rate(risk_free_rate)
    values, expected, covariance, _ = _validate_panel(panel, periods_per_year)
    bounds = _validate_weights_bounds(
        len(values.columns),
        minimum_weight,
        maximum_weight,
    )
    weights = np.full(len(values.columns), 1.0 / len(values.columns))
    _validate_solution(weights, bounds, expected)
    return _result(
        "equal_weight",
        weights,
        values.columns,
        expected,
        covariance,
        risk_free_rate,
        "baseline",
        0.0,
    )


def minimum_variance_portfolio(
    panel: ReturnPanel,
    periods_per_year: int,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> OptimizationResult:
    return _run_solver(
        "minimum_variance",
        panel,
        periods_per_year,
        0.0,
        minimum_weight,
        maximum_weight,
    )


def maximum_sharpe_portfolio(
    panel: ReturnPanel,
    periods_per_year: int,
    risk_free_rate: float = 0.0,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> OptimizationResult:
    return _run_solver(
        "maximum_sharpe",
        panel,
        periods_per_year,
        risk_free_rate,
        minimum_weight,
        maximum_weight,
    )


def target_return_portfolio(
    panel: ReturnPanel,
    periods_per_year: int,
    target_return_value: float,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> OptimizationResult:
    """Find a long-only portfolio for the requested annual return."""
    if (
        isinstance(target_return_value, bool)
        or not isinstance(target_return_value, Real)
        or not np.isfinite(target_return_value)
    ):
        raise OptimizationError("target_return_value must be finite")
    return _run_solver(
        "target_return",
        panel,
        periods_per_year,
        0.0,
        minimum_weight,
        maximum_weight,
        target_return_value,
    )


def efficient_frontier(
    panel: ReturnPanel,
    periods_per_year: int,
    points: int = 20,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> list[OptimizationResult]:
    if isinstance(points, bool) or not isinstance(points, Integral) or points < 2:
        raise OptimizationError("points must be an integer of at least 2")
    values, expected, _, _ = _validate_panel(panel, periods_per_year)
    bounds = _validate_weights_bounds(
        len(values.columns),
        minimum_weight,
        maximum_weight,
    )
    low, high = _feasible_return_range(expected, bounds)
    targets = np.linspace(low, high, points)
    frontier = [
        target_return_portfolio(
            panel,
            periods_per_year,
            float(target),
            minimum_weight,
            maximum_weight,
        )
        for target in targets
    ]
    if len(frontier) != points:
        raise OptimizationError("efficient frontier returned incomplete results")
    return frontier


def chronological_split(
    panel: ReturnPanel,
    train_fraction: float = 0.7,
) -> tuple[ReturnPanel, ReturnPanel]:
    if (
        isinstance(train_fraction, bool)
        or not isinstance(train_fraction, Real)
        or not np.isfinite(train_fraction)
        or not 0 < train_fraction < 1
    ):
        raise OptimizationError("train_fraction must be between 0 and 1")
    asset_count = len(panel.values.columns)
    split_at = int(len(panel.values) * train_fraction)
    if split_at <= asset_count or len(panel.values) - split_at < 2:
        raise OptimizationError("insufficient observations for train/test evaluation")
    train = ReturnPanel(
        panel.values.iloc[:split_at].copy(),
        panel.interval,
        panel.currency,
        dict(panel.asset_types),
    )
    test = ReturnPanel(
        panel.values.iloc[split_at:].copy(),
        panel.interval,
        panel.currency,
        dict(panel.asset_types),
    )
    return train, test


def evaluate_out_of_sample(
    train: ReturnPanel,
    test: ReturnPanel,
    periods_per_year: int,
    *,
    risk_free_rate: float = 0.0,
    transaction_cost_bps: float = 0.0,
    minimum_weight: float = 0.0,
    maximum_weight: float = 1.0,
) -> OutOfSampleResult:
    """Fit on training data and charge rebalancing cost at the test boundary."""
    if (
        train.interval != test.interval
        or train.currency != test.currency
        or list(train.values.columns) != list(test.values.columns)
        or train.asset_types != test.asset_types
    ):
        raise OptimizationError("train and test panels must have matching metadata")
    if (
        isinstance(transaction_cost_bps, bool)
        or not isinstance(transaction_cost_bps, Real)
        or not np.isfinite(transaction_cost_bps)
        or transaction_cost_bps < 0
        or transaction_cost_bps > 10000
    ):
        raise OptimizationError("transaction_cost_bps must be between 0 and 10000")

    strategies = {
        "equal_weight": equal_weight_baseline(
            train,
            periods_per_year,
            risk_free_rate,
            minimum_weight,
            maximum_weight,
        ),
        "minimum_variance": minimum_variance_portfolio(
            train,
            periods_per_year,
            minimum_weight,
            maximum_weight,
        ),
        "maximum_sharpe": maximum_sharpe_portfolio(
            train,
            periods_per_year,
            risk_free_rate,
            minimum_weight,
            maximum_weight,
        ),
    }

    metric_rows: list[dict[str, object]] = []
    strategy_returns: dict[str, pd.Series] = {}
    strategy_weights: dict[str, pd.Series] = {}
    initial_weights = np.full(len(train.values.columns), 1 / len(train.values.columns))

    for name, result in strategies.items():
        weights = result.weights.reindex(test.values.columns)
        gross = test.values.dot(weights)
        turnover = float(np.abs(weights.to_numpy() - initial_weights).sum() / 2)
        cost_fraction = turnover * transaction_cost_bps / 10000.0
        net = gross.copy()
        net.iloc[0] = (1.0 + net.iloc[0]) * (1.0 - cost_fraction) - 1.0
        strategy_returns[name] = net
        strategy_weights[name] = weights
        metric_rows.append(
            {
                "strategy": name,
                "currency": train.currency,
                "total_return": float(np.prod(1.0 + net.to_numpy()) - 1.0),
                "annualized_return": annualized_return(net, periods_per_year),
                "annualized_volatility": annualized_volatility(
                    net,
                    periods_per_year,
                ),
                "sharpe_ratio": sharpe_ratio(
                    net,
                    periods_per_year,
                    risk_free_rate,
                ),
                "maximum_drawdown": maximum_drawdown(net),
                "turnover": turnover,
                "transaction_cost_bps": transaction_cost_bps,
                "solver_execution_time_seconds": result.execution_time_seconds,
                "weights": weights.to_dict(),
            }
        )
    return OutOfSampleResult(
        metrics=pd.DataFrame(metric_rows).set_index("strategy"),
        net_returns=strategy_returns,
        weights=strategy_weights,
    )


def save_efficient_frontier_plot(
    frontier: list[OptimizationResult],
    output_path: str | Path,
) -> None:
    if len(frontier) < 2:
        raise OptimizationError("at least two frontier points are required")
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    output = Path(output_path)
    figure = Figure()
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    try:
        axes.plot(
            [result.annualized_volatility for result in frontier],
            [result.expected_annual_return for result in frontier],
            marker="o",
        )
        axes.set_xlabel("Annualized volatility")
        axes.set_ylabel("Expected annual return")
        axes.set_title("Efficient Frontier")
        axes.grid(True, alpha=0.3)
        figure.tight_layout()
        figure.savefig(output, dpi=160)
    finally:
        figure.clear()
