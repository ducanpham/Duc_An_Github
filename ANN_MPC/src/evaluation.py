"""
Evaluation Metrics for ANN-MPC Motion Cueing Algorithm
=======================================================
Provides quantitative evaluation of motion cueing fidelity:
    - RMSE (Root Mean Square Error)
    - False Cue Error (perception-threshold weighted integral)
    - Maximum Absolute Error
    - Pearson Correlation Coefficient
    - Multi-algorithm, multi-axis comparison DataFrames

References
----------
Reid & Nahon (1985): Perception thresholds for specific forces.
LaTeX symbols follow the convention in ``src/utils.py``.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd


# ============================================================================
# METRICS CALCULATOR
# ============================================================================
class MetricsCalculator:
    """Compute motion cueing evaluation metrics against perception thresholds.

    Parameters
    ----------
    config : dict
        Full project configuration dictionary.  Must contain an
        ``'evaluation'`` key with ``'perception_threshold'`` sub-keys
        ``'x'``, ``'y'``, ``'z'``.
    """

    def __init__(self, config: dict) -> None:
        eval_cfg = config["evaluation"]
        thresholds = eval_cfg["perception_threshold"]
        self.thresholds: Dict[str, float] = {
            "x": float(thresholds["x"]),
            "y": float(thresholds["y"]),
            "z": float(thresholds["z"]),
        }
        self.default_weight: str = eval_cfg.get("false_cue_weight", "uniform")

    # ------------------------------------------------------------------
    # Individual metrics
    # ------------------------------------------------------------------
    def rmse(self, sf_veh: np.ndarray, sf_sim: np.ndarray) -> float:
        r"""Root Mean Square Error.

        .. math::
            \mathrm{RMSE} = \sqrt{\frac{1}{N} \sum_{t=0}^{N-1}
            \bigl(sF_{\mathrm{veh}}(t) - sF_{\mathrm{sim}}(t)\bigr)^2}

        Parameters
        ----------
        sf_veh : np.ndarray, shape (N,)
            Vehicle reference specific-force time series.
        sf_sim : np.ndarray, shape (N,)
            Simulator specific-force time series.

        Returns
        -------
        float
            RMSE value (≥ 0).
        """
        sf_veh = np.asarray(sf_veh, dtype=np.float64)
        sf_sim = np.asarray(sf_sim, dtype=np.float64)
        return float(np.sqrt(np.mean((sf_veh - sf_sim) ** 2)))

    def false_cue_error(
        self,
        sf_sim: np.ndarray,
        threshold: float,
        dt: float = 0.01,
        weight: str = "uniform",
    ) -> float:
        r"""Weighted false-cue error integral.

        .. math::
            E_{\mathrm{false}} = \sum_{t} w(t) \cdot
            \max\bigl(0,\; |sF_{\mathrm{sim}}(t)| - \tau\bigr) \cdot \Delta t

        Supported weight functions:

        * ``'uniform'``:  :math:`w(t) = 1`
        * ``'linear'``:   :math:`w(t) = t / T`
        * ``'exponential'``: :math:`w(t) = \exp(t / T)`

        Parameters
        ----------
        sf_sim : np.ndarray, shape (N,)
            Simulator specific-force time series.
        threshold : float
            Perception threshold :math:`\tau` for the given axis.
        dt : float
            Sampling period in seconds.
        weight : str
            Weight function identifier (``'uniform'``, ``'linear'``, or
            ``'exponential'``).

        Returns
        -------
        float
            Weighted false-cue error integral (≥ 0).
        """
        sf_sim = np.asarray(sf_sim, dtype=np.float64)
        N = len(sf_sim)
        t = np.arange(N, dtype=np.float64) * dt
        T = t[-1] if N > 1 else 1.0  # total duration

        # Weight function
        weight = weight.lower()
        if weight == "uniform":
            w = np.ones(N, dtype=np.float64)
        elif weight == "linear":
            w = t / T if T > 0.0 else np.ones(N, dtype=np.float64)
        elif weight == "exponential":
            w = np.exp(t / T) if T > 0.0 else np.ones(N, dtype=np.float64)
        else:
            raise ValueError(
                f"Unknown weight function '{weight}'. "
                "Choose from 'uniform', 'linear', 'exponential'."
            )

        exceedance = np.maximum(0.0, np.abs(sf_sim) - threshold)
        return float(np.sum(w * exceedance * dt))

    def max_absolute_error(
        self, sf_veh: np.ndarray, sf_sim: np.ndarray
    ) -> float:
        """Maximum absolute error between vehicle and simulator signals.

        Parameters
        ----------
        sf_veh : np.ndarray, shape (N,)
        sf_sim : np.ndarray, shape (N,)

        Returns
        -------
        float
            :math:`\\max_t |sF_{\\mathrm{veh}}(t) - sF_{\\mathrm{sim}}(t)|`
        """
        sf_veh = np.asarray(sf_veh, dtype=np.float64)
        sf_sim = np.asarray(sf_sim, dtype=np.float64)
        return float(np.max(np.abs(sf_veh - sf_sim)))

    def correlation_coefficient(
        self, sf_veh: np.ndarray, sf_sim: np.ndarray
    ) -> float:
        """Pearson correlation coefficient between two signals.

        Parameters
        ----------
        sf_veh : np.ndarray, shape (N,)
        sf_sim : np.ndarray, shape (N,)

        Returns
        -------
        float
            Correlation in [-1, 1].  Returns 0.0 if either signal has
            zero variance.
        """
        sf_veh = np.asarray(sf_veh, dtype=np.float64)
        sf_sim = np.asarray(sf_sim, dtype=np.float64)
        if sf_veh.std() == 0.0 or sf_sim.std() == 0.0:
            return 0.0
        corr_matrix = np.corrcoef(sf_veh, sf_sim)
        return float(corr_matrix[0, 1])

    # ------------------------------------------------------------------
    # Aggregate helpers
    # ------------------------------------------------------------------
    def compute_all(
        self,
        sf_veh: np.ndarray,
        sf_sim: np.ndarray,
        axis_name: str,
        dt: float = 0.01,
    ) -> dict:
        """Compute all metrics for one axis.

        Parameters
        ----------
        sf_veh : np.ndarray, shape (N,)
            Vehicle reference signal for a single axis.
        sf_sim : np.ndarray, shape (N,)
            Simulator signal for a single axis.
        axis_name : str
            Axis identifier (``'x'``, ``'y'``, or ``'z'``).
        dt : float
            Sampling period in seconds.

        Returns
        -------
        dict
            Keys: ``'axis'``, ``'RMSE'``, ``'FalseCueError'``, ``'MAE'``,
            ``'Correlation'``.
        """
        threshold = self.thresholds[axis_name]
        return {
            "axis": axis_name,
            "RMSE": self.rmse(sf_veh, sf_sim),
            "FalseCueError": self.false_cue_error(
                sf_sim, threshold, dt=dt, weight=self.default_weight
            ),
            "MAE": self.max_absolute_error(sf_veh, sf_sim),
            "Correlation": self.correlation_coefficient(sf_veh, sf_sim),
        }

    def compute_comparison(
        self,
        sf_veh: np.ndarray,
        results: Dict[str, np.ndarray],
        dt: float = 0.01,
    ) -> pd.DataFrame:
        """Build a comparison DataFrame across algorithms and axes.

        Parameters
        ----------
        sf_veh : np.ndarray, shape (N, 3)
            Vehicle reference specific-force with columns for x, y, z.
        results : dict[str, np.ndarray]
            Mapping from algorithm name to its simulator specific-force
            array, each of shape ``(N, 3)``.
        dt : float
            Sampling period in seconds.

        Returns
        -------
        pd.DataFrame
            Columns: ``Algorithm``, ``Axis``, ``RMSE``, ``FalseCueError``,
            ``MAE``, ``Correlation``.
        """
        axis_names = ["x", "y", "z"]
        rows: List[dict] = []

        for algo_name, sf_sim in results.items():
            sf_sim = np.asarray(sf_sim, dtype=np.float64)
            sf_veh_arr = np.asarray(sf_veh, dtype=np.float64)
            for col_idx, axis in enumerate(axis_names):
                metrics = self.compute_all(
                    sf_veh_arr[:, col_idx],
                    sf_sim[:, col_idx],
                    axis_name=axis,
                    dt=dt,
                )
                rows.append(
                    {
                        "Algorithm": algo_name,
                        "Axis": axis,
                        "RMSE": metrics["RMSE"],
                        "FalseCueError": metrics["FalseCueError"],
                        "MAE": metrics["MAE"],
                        "Correlation": metrics["Correlation"],
                    }
                )

        return pd.DataFrame(rows)


# ============================================================================
# LATEX METRIC PARSER
# ============================================================================
def parse_metric_from_latex(latex_str: str) -> Callable:
    r"""Parse a metric formula from a LaTeX string and return a callable.

    Supported patterns
    ------------------
    * **RMSE**: Any string containing ``\mathrm{RMSE}`` or the literal word
      ``RMSE`` produces a callable with signature
      ``(sf_veh: np.ndarray, sf_sim: np.ndarray) -> float``.

    * **False Cue Error**: Any string containing ``E_{\mathrm{false}}`` or
      ``E_{false}`` or ``false.*cue`` produces a callable with signature
      ``(sf_sim: np.ndarray, threshold: float, dt: float) -> float``
      using uniform weighting.

    Parameters
    ----------
    latex_str : str
        LaTeX formula string.

    Returns
    -------
    callable
        A metric function corresponding to the parsed formula.

    Raises
    ------
    ValueError
        If the LaTeX string does not match any known metric pattern.

    Examples
    --------
    >>> fn = parse_metric_from_latex(r"\mathrm{RMSE} = \sqrt{\frac{1}{N}}")
    >>> fn(np.array([1.0, 2.0]), np.array([1.0, 2.0]))
    0.0
    """
    normalized = latex_str.strip()

    # ----- RMSE pattern -----
    if re.search(r"RMSE|\\mathrm\{RMSE\}", normalized, re.IGNORECASE):

        def _rmse(sf_veh: np.ndarray, sf_sim: np.ndarray) -> float:
            sf_veh = np.asarray(sf_veh, dtype=np.float64)
            sf_sim = np.asarray(sf_sim, dtype=np.float64)
            return float(np.sqrt(np.mean((sf_veh - sf_sim) ** 2)))

        return _rmse

    # ----- False Cue Error pattern -----
    if re.search(
        r"E_\{?\\?mathrm\{false\}\}?|E_\{false\}|false.*cue",
        normalized,
        re.IGNORECASE,
    ):

        def _false_cue(
            sf_sim: np.ndarray, threshold: float, dt: float = 0.01
        ) -> float:
            sf_sim = np.asarray(sf_sim, dtype=np.float64)
            exceedance = np.maximum(0.0, np.abs(sf_sim) - threshold)
            return float(np.sum(exceedance * dt))

        return _false_cue

    raise ValueError(
        f"Unable to parse metric from LaTeX string: '{latex_str}'. "
        "Supported patterns: RMSE, False Cue Error."
    )
