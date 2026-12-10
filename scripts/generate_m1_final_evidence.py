from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import scipy
import coverage

from backend.portfolio.models import Transaction
from backend.portfolio.optimization import (
    chronological_split,
    efficient_frontier,
    evaluate_out_of_sample,
    save_efficient_frontier_plot,
)
from backend.portfolio.performance import (
    AssetPriceHistory,
    build_return_panel,
    calculate_performance,
)
from backend.portfolio.repository import InMemoryTransactionRepository
from backend.portfolio.risk import (
    backtest_var,
    calculate_risk_metrics,
    rolling_historical_var,
)
from backend.portfolio.service import PortfolioService


OUTPUT = ROOT / "docs" / "evidence" / "M1_FINAL"
UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)
A_RETURNS = [
    0.02, 0.04, -0.01, 0.03, 0.00, 0.05,
    0.01, 0.03, 0.02, 0.04, -0.02, 0.03,
]
B_RETURNS = [
    0.01, 0.02, 0.00, 0.01, 0.015, 0.025,
    0.005, 0.015, 0.01, 0.02, -0.005, 0.01,
]


def _git(*arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _price_histories() -> list[AssetPriceHistory]:
    histories = []
    for asset_id, asset_type, returns in (
        ("stock:AAA", "stock", A_RETURNS),
        ("crypto:BTC", "crypto", B_RETURNS),
    ):
        prices = [100.0]
        for value in returns:
            prices.append(prices[-1] * (1.0 + value))
        index = pd.DatetimeIndex(
            [START + timedelta(days=offset) for offset in range(len(prices))]
        )
        histories.append(
            AssetPriceHistory(
                asset_id=asset_id,
                asset_type=asset_type,
                interval="daily",
                currency="USD",
                prices=pd.Series(prices, index=index, dtype="float64"),
            )
        )
    return histories


def _financial_smoke() -> dict[str, Decimal | str]:
    def transaction(
        transaction_id: str,
        transaction_type: str,
        quantity: str,
        price: str,
        fee: str,
        seconds: int,
    ) -> Transaction:
        timestamp = START + timedelta(seconds=seconds)
        return Transaction(
            portfolio_id="evidence",
            transaction_id=transaction_id,
            asset_id="crypto:BTC",
            transaction_type=transaction_type,
            quantity=Decimal(quantity),
            unit_price=Decimal(price),
            fee=Decimal(fee),
            currency="USD",
            executed_at=timestamp,
            created_at=timestamp,
        )

    service = PortfolioService(InMemoryTransactionRepository())
    items = [
        transaction("buy-1", "BUY", "2", "100", "2", 0),
        transaction("buy-2", "BUY", "1", "130", "1", 1),
        transaction("sell-1", "SELL", "1", "150", "1", 2),
    ]
    for item in items:
        service.create_transaction(item)

    holding = service.get_holdings("evidence")["crypto:BTC"]
    valuation = service.get_valuation(
        "evidence",
        {"crypto:BTC": Decimal("160")},
        {"crypto:BTC": "USD"},
    )
    realized = service.get_realized_pnl("evidence")["total"]
    initial_cost = Decimal("2") * Decimal("100") + Decimal("2")
    initial_cost += Decimal("1") * Decimal("130") + Decimal("1")
    actual = {
        "initial_cost": initial_cost,
        "average_cost": holding.average_cost,
        "remaining_quantity": holding.quantity,
        "remaining_cost_basis": holding.remaining_cost_basis,
        "realized_pnl": realized,
        "market_value": valuation["total_asset_market_value"],
        "unrealized_pnl": valuation["unrealized_pnl"],
        "total_pnl": valuation["total_pnl"],
        "unrealized_pnl_percent": (
            valuation["unrealized_pnl"]
            / holding.remaining_cost_basis
            * Decimal("100")
        ),
        "currency": valuation["currency"],
    }
    expected = {
        "initial_cost": Decimal("333"),
        "average_cost": Decimal("111"),
        "remaining_quantity": Decimal("2"),
        "remaining_cost_basis": Decimal("222"),
        "realized_pnl": Decimal("38"),
        "market_value": Decimal("320"),
        "unrealized_pnl": Decimal("98"),
        "total_pnl": Decimal("136"),
    }
    for field, expected_value in expected.items():
        if actual[field] != expected_value:
            raise AssertionError(
                f"Financial smoke mismatch for {field}: "
                f"{actual[field]} != {expected_value}"
            )
    return actual


def _run_tests() -> str:
    started = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    elapsed = time.perf_counter() - started
    content = [
        f"Command: {sys.executable} -m pytest -q",
        f"Exit code: {result.returncode}",
        f"Wall time seconds: {elapsed:.3f}",
        result.stdout.rstrip(),
    ]
    if result.stderr.strip():
        content.append(result.stderr.rstrip())
    (OUTPUT / "test_results.txt").write_text(
        "\n".join(content) + "\n",
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"pytest failed with exit code {result.returncode}; "
            "see docs/evidence/M1_FINAL/test_results.txt"
        )
    return result.stdout.strip()


def _run_coverage() -> str:
    descriptor, coverage_path = tempfile.mkstemp(
        prefix="m1-coverage-",
        suffix=".coverage",
    )
    os.close(descriptor)
    try:
        started = time.perf_counter()
        run = subprocess.run(
            [
                sys.executable,
                "-m",
                "coverage",
                "run",
                "--branch",
                "--data-file",
                coverage_path,
                "-m",
                "pytest",
                "-q",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        report = subprocess.run(
            [
                sys.executable,
                "-m",
                "coverage",
                "report",
                "--data-file",
                coverage_path,
                "--include=backend/portfolio/*",
                "-m",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        elapsed = time.perf_counter() - started
        content = [
            "Command: coverage run --branch -m pytest -q",
            f"Test exit code: {run.returncode}",
            f"Wall time seconds: {elapsed:.3f}",
            run.stdout.rstrip(),
            "Portfolio coverage report:",
            report.stdout.rstrip(),
        ]
        if run.stderr.strip():
            content.append(run.stderr.rstrip())
        if report.stderr.strip():
            content.append(report.stderr.rstrip())
        (OUTPUT / "coverage_report.txt").write_text(
            "\n".join(content) + "\n",
            encoding="utf-8",
        )
        if run.returncode != 0:
            raise RuntimeError("pytest failed during coverage execution")
        if report.returncode != 0:
            raise RuntimeError("coverage report generation failed")
        return report.stdout.strip()
    finally:
        if os.path.exists(coverage_path):
            os.remove(coverage_path)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    test_output = _run_tests()
    coverage_output = _run_coverage()
    smoke = _financial_smoke()
    pd.DataFrame(
        [
            {"metric": name, "value": str(value), "currency": smoke["currency"]}
            for name, value in smoke.items()
            if name != "currency"
        ]
    ).to_csv(OUTPUT / "financial_validation.csv", index=False)

    histories = _price_histories()
    panel = build_return_panel(histories)
    performance = calculate_performance(
        histories[0],
        periods_per_year=252,
        risk_free_rate=0.02,
        lookback_window=5,
    )
    pd.DataFrame(
        [
            {
                "metric": name,
                "value": performance[name],
                "asset_id": histories[0].asset_id,
                "interval": histories[0].interval,
                "periods_per_year": 252,
            }
            for name in (
                "cumulative_return",
                "annualized_return",
                "annualized_volatility",
                "sharpe_ratio",
                "maximum_drawdown",
            )
        ]
    ).to_csv(OUTPUT / "performance_metrics.csv", index=False)

    risk_returns = panel.values["stock:AAA"]
    risk = calculate_risk_metrics(
        risk_returns,
        Decimal("10000"),
        panel.currency,
        confidence=0.95,
        horizon=1,
    )
    pd.DataFrame(
        [
            {"metric": name, "value": str(value), "currency": risk["currency"]}
            for name, value in risk.items()
            if name.endswith(("_fraction", "_percent", "_amount"))
        ]
    ).to_csv(OUTPUT / "risk_metrics.csv", index=False)
    forecasts = rolling_historical_var(
        risk_returns,
        lookback_window=5,
        confidence=0.90,
    )
    backtest = backtest_var(risk_returns, forecasts, confidence=0.90)
    backtest["observations"].to_csv(OUTPUT / "risk_backtest.csv", index=True)

    train, test = chronological_split(panel, train_fraction=0.67)
    out_of_sample = evaluate_out_of_sample(
        train,
        test,
        periods_per_year=252,
        risk_free_rate=0.02,
        transaction_cost_bps=10,
    )
    optimization_rows = []
    for strategy, row in out_of_sample.metrics.iterrows():
        optimization_rows.append(
            {
                "strategy": strategy,
                **row.to_dict(),
                "weights": json.dumps(row["weights"], sort_keys=True),
                "train_observations": len(train.values),
                "test_observations": len(test.values),
                "interval": train.interval,
            }
        )
    pd.DataFrame(optimization_rows).to_csv(
        OUTPUT / "optimization_results.csv",
        index=False,
    )

    frontier = efficient_frontier(
        train,
        periods_per_year=252,
        points=15,
    )
    pd.DataFrame(
        [
            {
                "expected_annual_return": item.expected_annual_return,
                "annualized_volatility": item.annualized_volatility,
                "sharpe_ratio": item.sharpe_ratio,
                "solver_status": item.solver_status,
                "execution_time_seconds": item.execution_time_seconds,
                "weights": json.dumps(item.weights.to_dict(), sort_keys=True),
            }
            for item in frontier
        ]
    ).to_csv(OUTPUT / "efficient_frontier.csv", index=False)
    save_efficient_frontier_plot(
        frontier,
        OUTPUT / "efficient_frontier.png",
    )

    dataset = json.dumps(
        {"stock_returns": A_RETURNS, "crypto_returns": B_RETURNS},
        separators=(",", ":"),
    ).encode()
    environment = [
        "Dataset provenance: deterministic synthetic data; no live market source.",
        "Synthetic input SHA-256: " + hashlib.sha256(dataset).hexdigest(),
        "OS: " + platform.platform(),
        "Python: " + sys.version.split()[0],
        "NumPy: " + np.__version__,
        "Pandas: " + pd.__version__,
        "SciPy: " + scipy.__version__,
        "Coverage: " + coverage.__version__,
        "Git branch: " + _git("branch", "--show-current"),
        "Git HEAD: " + _git("rev-parse", "HEAD"),
        "Train/test split: chronological 8/4 daily return observations.",
        "Performance: periods_per_year=252; annual risk-free rate=0.02; lookback=5.",
        "Risk: confidence=0.95, horizon=1; parametric model assumes normal losses.",
        "Risk backtest: rolling historical VaR, confidence=0.90, lookback=5.",
        "Optimization: long-only; sum(weights)=1; transaction cost=10 bps.",
        "Monte Carlo/random seed: not used; all inputs and solver setup are deterministic.",
        "Phase 1 financial smoke: " + json.dumps(
            {name: str(value) for name, value in smoke.items()},
            sort_keys=True,
        ),
        "Test output: docs/evidence/M1_FINAL/test_results.txt",
        "Pytest summary: " + test_output.splitlines()[-1],
        "Coverage summary: " + coverage_output.splitlines()[-1],
    ]
    (OUTPUT / "environment.txt").write_text(
        "\n".join(environment) + "\n",
        encoding="utf-8",
    )
    git_status = "\n".join(
        [
            "branch: " + _git("branch", "--show-current"),
            "head: " + _git("rev-parse", "HEAD"),
            _git("status", "--short", "--branch"),
        ]
    )
    (OUTPUT / "git_status.txt").write_text(git_status + "\n", encoding="utf-8")
    print(test_output)
    print("FINANCIAL_SMOKE", json.dumps(
        {name: str(value) for name, value in smoke.items()},
        sort_keys=True,
    ))
    print("PERFORMANCE", performance)
    print("RISK", risk)
    print("VAR_BACKTEST_EXCEPTIONS", backtest["exceptions"])
    print("OUT_OF_SAMPLE", out_of_sample.metrics.to_dict(orient="index"))
    print("EFFICIENT_FRONTIER_POINTS", len(frontier))
    print("EVIDENCE_DIRECTORY", OUTPUT)


if __name__ == "__main__":
    main()
