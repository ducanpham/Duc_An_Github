"""
Publication-Quality Visualization for ANN-MPC Motion Cueing Algorithm
======================================================================
Generates comparative plots for motion cueing evaluation:
    - Time-series overlay (vehicle vs. algorithms vs. thresholds)
    - Grouped bar charts for metrics comparison
    - Training/validation loss curves
    - Prediction scatter plots with R² annotation
    - Full-report generation pipeline

All figures follow publication conventions:
    - Serif fonts, LaTeX-style axis labels
    - Consistent colour palette across the project
    - High-DPI output suitable for journal submissions

Colour palette (default, overridable via config):
    vehicle_ref  → #2196F3 (blue)
    cw_mca       → #4CAF50 (green)
    mpc_oc_mca   → #FF9800 (orange)
    ann_mpc      → #F44336 (red)
    threshold    → #E91E63 (pink-red)
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

# ============================================================================
# DEFAULT COLOUR PALETTE
# ============================================================================
COLOR_PALETTE: Dict[str, str] = {
    "vehicle_ref": "#2196F3",
    "cw_mca": "#4CAF50",
    "mpc_oc_mca": "#FF9800",
    "ann_mpc": "#F44336",
    "threshold": "#E91E63",
}

# ============================================================================
# MATPLOTLIB RC CONFIGURATION (publication quality)
# ============================================================================
_RC_PARAMS: Dict[str, object] = {
    "font.family": "serif",
    "font.size": 11,
    "axes.titlesize": 13,
    "axes.labelsize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 9,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "lines.linewidth": 1.5,
    "axes.grid": True,
    "grid.alpha": 0.3,
}

matplotlib.rcParams.update(_RC_PARAMS)

# Prefer the 'seaborn-v0_8-whitegrid' style if available; fall back silently.
try:
    plt.style.use("seaborn-v0_8-whitegrid")
except OSError:
    try:
        plt.style.use("seaborn-whitegrid")
    except OSError:
        pass  # keep default

# ============================================================================
# ALGORITHM PLOT STYLE MAP
# ============================================================================
# Defines colour, linestyle and linewidth for each algorithm key that appears
# in *algorithm_results* dictionaries.
_ALGO_STYLES: Dict[str, Dict[str, object]] = {
    "CW-MCA": {
        "color": COLOR_PALETTE["cw_mca"],
        "linestyle": "--",
        "linewidth": 1.5,
    },
    "MPC/OC-MCA": {
        "color": COLOR_PALETTE["mpc_oc_mca"],
        "linestyle": "-.",
        "linewidth": 1.5,
    },
    "ANN-MPC": {
        "color": COLOR_PALETTE["ann_mpc"],
        "linestyle": "-",
        "linewidth": 1.5,
    },
}

# Default axis labels using LaTeX-style notation
_DEFAULT_AXIS_LABELS: List[str] = [
    r"$sF_x$ [m/s²]",
    r"$sF_y$ [m/s²]",
    r"$sF_z$ [m/s²]",
]


# ============================================================================
# TIME-SERIES COMPARISON PLOT
# ============================================================================
def plot_time_series_comparison(
    time: np.ndarray,
    sf_veh: np.ndarray,
    algorithm_results: Dict[str, np.ndarray],
    thresholds: Dict[str, float],
    axis_labels: Optional[List[str]] = None,
    title: Optional[str] = None,
    save_path: Optional[str] = None,
) -> Tuple[plt.Figure, np.ndarray]:
    """Create a 3×1 subplot comparing specific-force time series.

    Parameters
    ----------
    time : np.ndarray, shape (N,)
        Time vector in seconds.
    sf_veh : np.ndarray, shape (N, 3)
        Vehicle reference specific forces (x, y, z columns).
    algorithm_results : dict[str, np.ndarray]
        Mapping from algorithm name (e.g. ``'CW-MCA'``) to its
        simulator specific-force array of shape ``(N, 3)``.
    thresholds : dict[str, float]
        Perception thresholds keyed by ``'x'``, ``'y'``, ``'z'``.
    axis_labels : list[str] or None
        Custom y-axis labels for the three subplots.  Defaults to
        LaTeX-style labels ``['$sF_x$ [m/s²]', …]``.
    title : str or None
        Overall figure title (suptitle).
    save_path : str or None
        If provided, save figure to this path.

    Returns
    -------
    fig : matplotlib.figure.Figure
    axes : np.ndarray of matplotlib.axes.Axes
    """
    if axis_labels is None:
        axis_labels = _DEFAULT_AXIS_LABELS

    threshold_keys = ["x", "y", "z"]

    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)

    for ax_idx, ax in enumerate(axes):
        # Vehicle reference
        ax.plot(
            time,
            sf_veh[:, ax_idx],
            color=COLOR_PALETTE["vehicle_ref"],
            linewidth=2,
            linestyle="-",
            label="Vehicle Reference",
        )

        # Algorithm results
        for algo_name, sf_algo in algorithm_results.items():
            style = _ALGO_STYLES.get(
                algo_name,
                {"color": "#888888", "linestyle": "-", "linewidth": 1.5},
            )
            ax.plot(
                time,
                sf_algo[:, ax_idx],
                color=style["color"],
                linestyle=style["linestyle"],
                linewidth=style["linewidth"],
                label=algo_name,
            )

        # Perception threshold bands
        thr = thresholds[threshold_keys[ax_idx]]
        ax.axhline(
            y=thr,
            color=COLOR_PALETTE["threshold"],
            linestyle="--",
            linewidth=1.0,
            label="Perception Threshold" if ax_idx == 0 else None,
        )
        ax.axhline(
            y=-thr,
            color=COLOR_PALETTE["threshold"],
            linestyle="--",
            linewidth=1.0,
        )

        ax.set_ylabel(axis_labels[ax_idx])

    # Legend on the first subplot, outside top-right
    axes[0].legend(
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
        borderaxespad=0.0,
        frameon=True,
    )

    axes[-1].set_xlabel("Time [s]")

    if title is not None:
        fig.suptitle(title, fontsize=14, fontweight="bold", y=1.02)

    fig.tight_layout()

    if save_path is not None:
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, bbox_inches="tight")

    return fig, axes


# ============================================================================
# METRICS BAR CHART
# ============================================================================
def plot_metrics_bar_chart(
    metrics_df: pd.DataFrame,
    metric_name: str = "RMSE",
    save_path: Optional[str] = None,
) -> Tuple[plt.Figure, plt.Axes]:
    """Grouped bar chart for a single metric across axes and algorithms.

    Parameters
    ----------
    metrics_df : pd.DataFrame
        DataFrame returned by
        :pymeth:`evaluation.MetricsCalculator.compute_comparison`.
        Expected columns: ``Algorithm``, ``Axis``, and the *metric_name*.
    metric_name : str
        Column name of the metric to plot (e.g. ``'RMSE'``,
        ``'FalseCueError'``, ``'MAE'``, ``'Correlation'``).
    save_path : str or None
        If provided, save figure to this path.

    Returns
    -------
    fig : matplotlib.figure.Figure
    ax : matplotlib.axes.Axes
    """
    # Map axis letters to LaTeX-style labels for the x-ticks
    axis_map = {"x": r"$sF_x$", "y": r"$sF_y$", "z": r"$sF_z$"}
    df = metrics_df.copy()
    df["AxisLabel"] = df["Axis"].map(axis_map)

    algorithms = df["Algorithm"].unique()
    axes_labels = df["AxisLabel"].unique()

    # Build algorithm → colour mapping
    algo_color_keys = {
        "CW-MCA": "cw_mca",
        "MPC/OC-MCA": "mpc_oc_mca",
        "ANN-MPC": "ann_mpc",
    }

    n_algos = len(algorithms)
    n_axes = len(axes_labels)
    bar_width = 0.8 / max(n_algos, 1)
    x_pos = np.arange(n_axes)

    fig, ax = plt.subplots(figsize=(10, 6))

    for algo_idx, algo in enumerate(algorithms):
        subset = df[df["Algorithm"] == algo].sort_values("Axis")
        values = subset[metric_name].values
        positions = x_pos + (algo_idx - (n_algos - 1) / 2) * bar_width
        color_key = algo_color_keys.get(algo, "vehicle_ref")
        color = COLOR_PALETTE.get(color_key, "#888888")

        bars = ax.bar(
            positions,
            values,
            width=bar_width,
            color=color,
            label=algo,
            edgecolor="white",
            linewidth=0.5,
        )

        # Value labels on top of each bar
        for bar, val in zip(bars, values):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height(),
                f"{val:.4f}",
                ha="center",
                va="bottom",
                fontsize=8,
            )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(axes_labels)
    ax.set_xlabel("Axis")

    unit_map = {
        "RMSE": "[m/s²]",
        "FalseCueError": "[m/s² · s]",
        "MAE": "[m/s²]",
        "Correlation": "[-]",
    }
    unit = unit_map.get(metric_name, "")
    ax.set_ylabel(f"{metric_name} {unit}")
    ax.set_title(f"{metric_name} Comparison Across Axes and Algorithms")
    ax.legend(frameon=True)

    fig.tight_layout()

    if save_path is not None:
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, bbox_inches="tight")

    return fig, ax


# ============================================================================
# TRAINING LOSS CURVES
# ============================================================================
def plot_training_loss(
    train_losses: List[float],
    val_losses: List[float],
    save_path: Optional[str] = None,
) -> Tuple[plt.Figure, plt.Axes]:
    """Plot training and validation loss vs. epoch on a log-scale y-axis.

    Parameters
    ----------
    train_losses : list[float]
        Per-epoch training loss values.
    val_losses : list[float]
        Per-epoch validation loss values.
    save_path : str or None
        If provided, save figure to this path.

    Returns
    -------
    fig : matplotlib.figure.Figure
    ax : matplotlib.axes.Axes
    """
    epochs = np.arange(1, len(train_losses) + 1)

    fig, ax = plt.subplots(figsize=(10, 6))

    ax.plot(
        epochs,
        train_losses,
        color=COLOR_PALETTE["ann_mpc"],
        linewidth=1.5,
        label="Training Loss",
    )
    ax.plot(
        epochs,
        val_losses,
        color=COLOR_PALETTE["vehicle_ref"],
        linewidth=1.5,
        linestyle="--",
        label="Validation Loss",
    )

    ax.set_yscale("log")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Loss (log scale)")
    ax.set_title("Training and Validation Loss")
    ax.legend(frameon=True)
    ax.grid(True, which="both", alpha=0.3)

    fig.tight_layout()

    if save_path is not None:
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, bbox_inches="tight")

    return fig, ax


# ============================================================================
# PREDICTION SCATTER PLOT
# ============================================================================
def plot_prediction_scatter(
    actual: np.ndarray,
    predicted: np.ndarray,
    labels: Tuple[str, str] = ("Actual", "Predicted"),
    save_path: Optional[str] = None,
) -> Tuple[plt.Figure, np.ndarray]:
    """Scatter plots of actual vs. predicted values with identity line.

    Creates a 1×2 figure: left panel for *state* predictions, right panel
    for *control* predictions.  ``actual`` and ``predicted`` are expected
    to be 2-D arrays where:

    * columns 0–5 → state variables  (used in left panel, averaged)
    * columns 6–8 → control variables (used in right panel, averaged)

    If fewer than 9 columns are provided the function gracefully falls
    back to a single scatter panel using all columns.

    Parameters
    ----------
    actual : np.ndarray, shape (N, D)
        Ground-truth values.
    predicted : np.ndarray, shape (N, D)
        Model predictions.
    labels : tuple[str, str]
        Axis labels ``(x_label, y_label)``.
    save_path : str or None
        If provided, save figure to this path.

    Returns
    -------
    fig : matplotlib.figure.Figure
    axes : np.ndarray of matplotlib.axes.Axes
    """
    actual = np.asarray(actual, dtype=np.float64)
    predicted = np.asarray(predicted, dtype=np.float64)

    # Ensure 2-D
    if actual.ndim == 1:
        actual = actual.reshape(-1, 1)
    if predicted.ndim == 1:
        predicted = predicted.reshape(-1, 1)

    n_cols = actual.shape[1]

    def _r_squared(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        ss_res = np.sum((y_true - y_pred) ** 2)
        ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
        if ss_tot == 0.0:
            return 1.0 if ss_res == 0.0 else 0.0
        return float(1.0 - ss_res / ss_tot)

    def _scatter_panel(
        ax: plt.Axes,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        panel_title: str,
    ) -> None:
        ax.scatter(
            y_true,
            y_pred,
            s=8,
            alpha=0.4,
            color=COLOR_PALETTE["vehicle_ref"],
            edgecolors="none",
        )
        # Identity line
        lims = [
            min(y_true.min(), y_pred.min()),
            max(y_true.max(), y_pred.max()),
        ]
        margin = (lims[1] - lims[0]) * 0.05 or 0.1
        lims = [lims[0] - margin, lims[1] + margin]
        ax.plot(lims, lims, "--", color="gray", linewidth=1.0, label="y = x")
        ax.set_xlim(lims)
        ax.set_ylim(lims)

        r2 = _r_squared(y_true, y_pred)
        ax.annotate(
            f"$R^2 = {r2:.4f}$",
            xy=(0.05, 0.92),
            xycoords="axes fraction",
            fontsize=11,
            bbox=dict(boxstyle="round,pad=0.3", fc="wheat", alpha=0.5),
        )
        ax.set_xlabel(labels[0])
        ax.set_ylabel(labels[1])
        ax.set_title(panel_title)
        ax.set_aspect("equal", adjustable="box")

    if n_cols >= 9:
        # State (cols 0-5) and Control (cols 6-8)
        fig, axes = plt.subplots(1, 2, figsize=(14, 6))
        state_actual = actual[:, :6].flatten()
        state_pred = predicted[:, :6].flatten()
        ctrl_actual = actual[:, 6:9].flatten()
        ctrl_pred = predicted[:, 6:9].flatten()

        _scatter_panel(axes[0], state_actual, state_pred, "State Prediction")
        _scatter_panel(axes[1], ctrl_actual, ctrl_pred, "Control Prediction")
    else:
        # Fallback: split in half
        mid = max(n_cols // 2, 1)
        fig, axes = plt.subplots(1, 2, figsize=(14, 6))
        left_actual = actual[:, :mid].flatten()
        left_pred = predicted[:, :mid].flatten()
        right_actual = actual[:, mid:].flatten()
        right_pred = predicted[:, mid:].flatten()

        _scatter_panel(axes[0], left_actual, left_pred, "State Prediction")
        _scatter_panel(axes[1], right_actual, right_pred, "Control Prediction")

    fig.tight_layout()

    if save_path is not None:
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        fig.savefig(save_path, bbox_inches="tight")

    return fig, axes


# ============================================================================
# FULL REPORT GENERATOR
# ============================================================================
def plot_full_report(
    time: np.ndarray,
    sf_veh: np.ndarray,
    algorithm_results: Dict[str, np.ndarray],
    metrics_df: pd.DataFrame,
    thresholds: Dict[str, float],
    train_losses: Optional[List[float]] = None,
    val_losses: Optional[List[float]] = None,
    output_dir: Optional[str] = None,
) -> List[str]:
    """Generate all evaluation plots and optionally save to *output_dir*.

    Parameters
    ----------
    time : np.ndarray, shape (N,)
    sf_veh : np.ndarray, shape (N, 3)
    algorithm_results : dict[str, np.ndarray]
    metrics_df : pd.DataFrame
    thresholds : dict[str, float]
    train_losses : list[float] or None
    val_losses : list[float] or None
    output_dir : str or None
        Directory to save all generated figures.

    Returns
    -------
    list[str]
        Absolute paths of all saved figure files.  Empty if
        *output_dir* is ``None``.
    """
    saved_paths: List[str] = []

    def _save_path(filename: str) -> Optional[str]:
        if output_dir is None:
            return None
        os.makedirs(output_dir, exist_ok=True)
        path = os.path.join(output_dir, filename)
        saved_paths.append(os.path.abspath(path))
        return path

    # 1. Time-series comparison
    plot_time_series_comparison(
        time,
        sf_veh,
        algorithm_results,
        thresholds,
        title="Specific Force Comparison",
        save_path=_save_path("time_series_comparison.png"),
    )

    # 2. Metric bar charts (one per metric)
    for metric in ["RMSE", "FalseCueError", "MAE", "Correlation"]:
        if metric in metrics_df.columns:
            plot_metrics_bar_chart(
                metrics_df,
                metric_name=metric,
                save_path=_save_path(f"bar_chart_{metric.lower()}.png"),
            )

    # 3. Training loss curve (if data provided)
    if train_losses is not None and val_losses is not None:
        plot_training_loss(
            train_losses,
            val_losses,
            save_path=_save_path("training_loss.png"),
        )

    return saved_paths
