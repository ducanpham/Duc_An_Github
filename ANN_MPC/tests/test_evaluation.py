"""
Tests for evaluation metrics and visualization modules
=======================================================
Validates:
    - MetricsCalculator (RMSE, false cue error, MAE, correlation)
    - Comparison DataFrame structure
    - Visualization functions (figure creation, axis scale)

Uses the matplotlib 'Agg' backend so tests run headlessly.
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")  # noqa: E402  — must precede pyplot import

import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from src.evaluation import MetricsCalculator, parse_metric_from_latex
from src.visualization import (
    plot_metrics_bar_chart,
    plot_time_series_comparison,
    plot_training_loss,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def eval_config() -> dict:
    """Minimal configuration dict for MetricsCalculator."""
    return {
        "evaluation": {
            "perception_threshold": {"x": 0.17, "y": 0.17, "z": 0.28},
            "false_cue_weight": "uniform",
        }
    }


@pytest.fixture
def calculator(eval_config) -> MetricsCalculator:
    return MetricsCalculator(eval_config)


@pytest.fixture(autouse=True)
def _close_all_figures():
    """Close all matplotlib figures after every test."""
    yield
    plt.close("all")


# ===========================================================================
# MetricsCalculator — RMSE
# ===========================================================================

class TestRMSE:
    def test_rmse_perfect(self, calculator: MetricsCalculator) -> None:
        """RMSE of identical arrays must be exactly 0."""
        signal = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert calculator.rmse(signal, signal) == 0.0

    def test_rmse_known_value(self, calculator: MetricsCalculator) -> None:
        """Verify RMSE against a hand-calculated value.

        sf_veh = [1, 2, 3],  sf_sim = [1.5, 2.5, 3.5]
        errors² = [0.25, 0.25, 0.25]  →  mean = 0.25  →  RMSE = 0.5
        """
        sf_veh = np.array([1.0, 2.0, 3.0])
        sf_sim = np.array([1.5, 2.5, 3.5])
        expected = 0.5
        assert math.isclose(calculator.rmse(sf_veh, sf_sim), expected, rel_tol=1e-9)


# ===========================================================================
# MetricsCalculator — False Cue Error
# ===========================================================================

class TestFalseCueError:
    def test_false_cue_error_below_threshold(
        self, calculator: MetricsCalculator
    ) -> None:
        """When all values are below threshold, false cue error is 0."""
        # threshold for x = 0.17
        sf_sim = np.array([0.05, -0.10, 0.15, 0.0, -0.16])
        result = calculator.false_cue_error(sf_sim, threshold=0.17, dt=0.01)
        assert result == 0.0

    def test_false_cue_error_above_threshold(
        self, calculator: MetricsCalculator
    ) -> None:
        """Verify correct computation when values exceed threshold.

        sf_sim = [0.0, 0.5], threshold = 0.17, dt = 0.01, uniform
        exceedances = [0.0, 0.33]
        E_false = (0.0 * 0.01) + (0.33 * 0.01) = 0.0033
        """
        sf_sim = np.array([0.0, 0.5])
        result = calculator.false_cue_error(sf_sim, threshold=0.17, dt=0.01)
        expected = (0.5 - 0.17) * 0.01
        assert math.isclose(result, expected, rel_tol=1e-9)

    def test_false_cue_weight_uniform(
        self, calculator: MetricsCalculator
    ) -> None:
        """Uniform weight: w(t) = 1 for all t."""
        sf_sim = np.array([0.3, 0.4, 0.5])
        threshold = 0.17
        dt = 0.01
        exceedances = np.array([0.13, 0.23, 0.33])
        expected = np.sum(exceedances) * dt
        result = calculator.false_cue_error(sf_sim, threshold, dt, weight="uniform")
        assert math.isclose(result, expected, rel_tol=1e-9)

    def test_false_cue_weight_linear(
        self, calculator: MetricsCalculator
    ) -> None:
        """Linear weight: w(t) = t / T."""
        sf_sim = np.array([0.3, 0.4, 0.5])
        threshold = 0.17
        dt = 0.01
        t = np.array([0.0, 0.01, 0.02])
        T = 0.02
        w = t / T  # [0.0, 0.5, 1.0]
        exceedances = np.array([0.13, 0.23, 0.33])
        expected = float(np.sum(w * exceedances * dt))
        result = calculator.false_cue_error(sf_sim, threshold, dt, weight="linear")
        assert math.isclose(result, expected, rel_tol=1e-9)

    def test_false_cue_weight_exponential(
        self, calculator: MetricsCalculator
    ) -> None:
        """Exponential weight: w(t) = exp(t / T)."""
        sf_sim = np.array([0.3, 0.4, 0.5])
        threshold = 0.17
        dt = 0.01
        t = np.array([0.0, 0.01, 0.02])
        T = 0.02
        w = np.exp(t / T)  # [1.0, exp(0.5), exp(1.0)]
        exceedances = np.array([0.13, 0.23, 0.33])
        expected = float(np.sum(w * exceedances * dt))
        result = calculator.false_cue_error(
            sf_sim, threshold, dt, weight="exponential"
        )
        assert math.isclose(result, expected, rel_tol=1e-9)


# ===========================================================================
# MetricsCalculator — Correlation
# ===========================================================================

class TestCorrelation:
    def test_correlation_perfect(self, calculator: MetricsCalculator) -> None:
        """Correlation of identical (non-constant) arrays should be 1.0."""
        signal = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert math.isclose(
            calculator.correlation_coefficient(signal, signal), 1.0, rel_tol=1e-9
        )

    def test_correlation_anti(self, calculator: MetricsCalculator) -> None:
        """Perfectly anti-correlated signals → –1.0."""
        a = np.array([1.0, 2.0, 3.0])
        b = np.array([3.0, 2.0, 1.0])
        assert math.isclose(
            calculator.correlation_coefficient(a, b), -1.0, rel_tol=1e-9
        )


# ===========================================================================
# MetricsCalculator — compute_comparison DataFrame
# ===========================================================================

class TestComputeComparison:
    def test_compute_comparison_dataframe(
        self, calculator: MetricsCalculator
    ) -> None:
        """Verify the returned DataFrame has expected columns and row count."""
        N = 100
        np.random.seed(42)
        sf_veh = np.random.randn(N, 3)
        results = {
            "CW-MCA": sf_veh + np.random.randn(N, 3) * 0.1,
            "MPC/OC-MCA": sf_veh + np.random.randn(N, 3) * 0.05,
            "ANN-MPC": sf_veh + np.random.randn(N, 3) * 0.02,
        }

        df = calculator.compute_comparison(sf_veh, results, dt=0.01)

        # Expected columns
        expected_cols = {"Algorithm", "Axis", "RMSE", "FalseCueError", "MAE", "Correlation"}
        assert set(df.columns) == expected_cols

        # 3 algorithms × 3 axes = 9 rows
        assert len(df) == 9

        # Each algorithm appears 3 times
        for algo in results:
            assert (df["Algorithm"] == algo).sum() == 3

        # All metric values are finite
        for col in ["RMSE", "FalseCueError", "MAE", "Correlation"]:
            assert df[col].notna().all()
            assert np.all(np.isfinite(df[col].values))


# ===========================================================================
# parse_metric_from_latex
# ===========================================================================

class TestParseMetricFromLatex:
    def test_rmse_parse(self) -> None:
        fn = parse_metric_from_latex(r"\mathrm{RMSE} = \sqrt{\frac{1}{N}}")
        a = np.array([1.0, 2.0, 3.0])
        b = np.array([1.0, 2.0, 3.0])
        assert fn(a, b) == 0.0

    def test_false_cue_parse(self) -> None:
        fn = parse_metric_from_latex(r"E_{\mathrm{false}} = \sum w(t)")
        sf = np.array([0.0, 0.0])
        assert fn(sf, threshold=1.0) == 0.0

    def test_unknown_raises(self) -> None:
        with pytest.raises(ValueError, match="Unable to parse"):
            parse_metric_from_latex(r"\int_0^\infty x dx")


# ===========================================================================
# Visualization — time series
# ===========================================================================

class TestPlotTimeSeries:
    def test_plot_time_series_creates_figure(self) -> None:
        """plot_time_series_comparison must return a Figure and 3 Axes."""
        N = 50
        time = np.linspace(0, 1, N)
        sf_veh = np.random.randn(N, 3)
        algo_results = {
            "CW-MCA": np.random.randn(N, 3),
            "MPC/OC-MCA": np.random.randn(N, 3),
            "ANN-MPC": np.random.randn(N, 3),
        }
        thresholds = {"x": 0.17, "y": 0.17, "z": 0.28}

        fig, axes = plot_time_series_comparison(
            time, sf_veh, algo_results, thresholds
        )

        assert isinstance(fig, plt.Figure)
        assert len(axes) == 3


# ===========================================================================
# Visualization — bar chart
# ===========================================================================

class TestPlotBarChart:
    def test_plot_bar_chart_creates_figure(self) -> None:
        """plot_metrics_bar_chart must return a Figure and Axes."""
        df = pd.DataFrame(
            {
                "Algorithm": ["CW-MCA", "CW-MCA", "CW-MCA",
                              "ANN-MPC", "ANN-MPC", "ANN-MPC"],
                "Axis": ["x", "y", "z", "x", "y", "z"],
                "RMSE": [0.12, 0.15, 0.10, 0.05, 0.06, 0.04],
                "FalseCueError": [0.01, 0.02, 0.01, 0.005, 0.006, 0.004],
                "MAE": [0.20, 0.25, 0.18, 0.08, 0.09, 0.07],
                "Correlation": [0.85, 0.80, 0.90, 0.95, 0.94, 0.97],
            }
        )

        fig, ax = plot_metrics_bar_chart(df, metric_name="RMSE")

        assert isinstance(fig, plt.Figure)
        assert isinstance(ax, plt.Axes)


# ===========================================================================
# Visualization — training loss
# ===========================================================================

class TestPlotTrainingLoss:
    def test_plot_training_loss_log_scale(self) -> None:
        """Y-axis of training loss plot must use log scale."""
        train = [1.0, 0.5, 0.25, 0.125, 0.0625]
        val = [1.1, 0.55, 0.28, 0.14, 0.07]

        fig, ax = plot_training_loss(train, val)

        assert isinstance(fig, plt.Figure)
        assert ax.get_yscale() == "log"
