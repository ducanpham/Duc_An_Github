"""
Data Pipeline for ANN-MPC Motion Cueing Algorithm
===================================================
Handles:
    - CSV loading and column parsing
    - Time-shifted next-state construction (x_S_next = x_S_t[t+1])
    - Gaussian noise augmentation on simulator state
    - Z-score normalization with stored parameters
    - Sequential train/val/test splitting (preserves temporal order)
    - PyTorch Dataset and DataLoader creation

All column names follow the convention defined in ``src.utils.CSV_COLUMNS``.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader, Dataset

from src.utils import CSV_COLUMNS


# =============================================================================
# PYTORCH DATASET
# =============================================================================
class MotionCueingDataset(Dataset):
    """PyTorch Dataset wrapping pre-processed motion-cueing arrays.

    Parameters
    ----------
    x_D_t : np.ndarray
        Vehicle state array, shape ``(N, 6)``.
    x_S_t : np.ndarray
        Simulator state array, shape ``(N, 6)``.
    u_S_opt : np.ndarray
        Optimal control input array, shape ``(N, 3)``.
    x_S_next : np.ndarray
        Next simulator state array, shape ``(N, 6)``.
    """

    def __init__(
        self,
        x_D_t: np.ndarray,
        x_S_t: np.ndarray,
        u_S_opt: np.ndarray,
        x_S_next: np.ndarray,
    ) -> None:
        N = x_D_t.shape[0]
        assert x_S_t.shape[0] == N, "x_S_t length mismatch"
        assert u_S_opt.shape[0] == N, "u_S_opt length mismatch"
        assert x_S_next.shape[0] == N, "x_S_next length mismatch"

        self.x_D_t = torch.tensor(x_D_t, dtype=torch.float32)
        self.x_S_t = torch.tensor(x_S_t, dtype=torch.float32)
        self.u_S_opt = torch.tensor(u_S_opt, dtype=torch.float32)
        self.x_S_next = torch.tensor(x_S_next, dtype=torch.float32)

    def __len__(self) -> int:
        return self.x_D_t.shape[0]

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        return {
            "x_D_t": self.x_D_t[idx],
            "x_S_t": self.x_S_t[idx],
            "u_S_opt": self.u_S_opt[idx],
            "x_S_next": self.x_S_next[idx],
        }


# =============================================================================
# DATA PIPELINE
# =============================================================================
class DataPipeline:
    """End-to-end data pipeline: CSV → DataLoaders.

    Parameters
    ----------
    config : dict
        Full project configuration.  The ``data`` section is used for
        default ``csv_path``, ``noise_std``, split ratios, etc.
    """

    def __init__(self, config: dict) -> None:
        self.config = config
        self.data_cfg: dict = config.get("data", {})

        # Normalization parameters — populated by ``normalize(fit=True)``
        self.norm_params: Dict[str, Dict[str, np.ndarray]] = {}

    # -----------------------------------------------------------------
    # CSV loading
    # -----------------------------------------------------------------
    def load_csv(self, csv_path: str) -> pd.DataFrame:
        """Load a CSV file and strip whitespace from column names.

        Parameters
        ----------
        csv_path : str
            Path to the CSV file.

        Returns
        -------
        pd.DataFrame
            Loaded DataFrame with clean column names.
        """
        df = pd.read_csv(csv_path)
        df.columns = df.columns.str.strip()
        return df

    # -----------------------------------------------------------------
    # Tensor parsing
    # -----------------------------------------------------------------
    def parse_tensors(self, df: pd.DataFrame) -> Dict[str, np.ndarray]:
        """Split a DataFrame into named numpy arrays using ``CSV_COLUMNS``.

        The next simulator state ``x_S_next`` is obtained by shifting
        ``x_S_t`` forward by one timestep (row *i+1*).  The last row of
        every other array is dropped so that all arrays share the same
        length ``N - 1``.

        Parameters
        ----------
        df : pd.DataFrame
            Raw DataFrame with all required columns.

        Returns
        -------
        dict
            Mapping of ``{'x_D_t', 'x_S_t', 'u_S_opt', 'x_S_next',
            'timestamps'}`` to ``np.ndarray``.
        """
        x_D_t = df[CSV_COLUMNS["x_D_t"]].values.astype(np.float64)
        x_S_t = df[CSV_COLUMNS["x_S_t"]].values.astype(np.float64)
        u_S_opt = df[CSV_COLUMNS["u_S_opt"]].values.astype(np.float64)
        timestamps = df[CSV_COLUMNS["timestamp"]].values.astype(np.float64)

        # x_S_next[i] = x_S_t[i+1]  →  drop last row from others
        x_S_next = x_S_t[1:].copy()
        x_D_t = x_D_t[:-1]
        x_S_t = x_S_t[:-1]
        u_S_opt = u_S_opt[:-1]
        timestamps = timestamps[:-1]

        return {
            "x_D_t": x_D_t,
            "x_S_t": x_S_t,
            "u_S_opt": u_S_opt,
            "x_S_next": x_S_next,
            "timestamps": timestamps,
        }

    # -----------------------------------------------------------------
    # Gaussian noise augmentation
    # -----------------------------------------------------------------
    @staticmethod
    def add_gaussian_noise(x_S_t: np.ndarray, noise_std: float) -> np.ndarray:
        """Add i.i.d. Gaussian noise to the simulator state.

        Parameters
        ----------
        x_S_t : np.ndarray
            Simulator state array, shape ``(N, 6)``.
        noise_std : float
            Standard deviation σ of the Gaussian noise ``N(0, σ²)``.

        Returns
        -------
        np.ndarray
            Noisy copy of ``x_S_t`` (original is **not** modified).
        """
        noise = np.random.normal(loc=0.0, scale=noise_std, size=x_S_t.shape)
        return x_S_t + noise

    # -----------------------------------------------------------------
    # Z-score normalization
    # -----------------------------------------------------------------
    def normalize(self, data: Dict[str, np.ndarray], fit: bool = True) -> Dict[str, np.ndarray]:
        """Apply per-feature-group Z-score normalization.

        When ``fit=True`` (training set), mean and std are computed and
        stored in ``self.norm_params``.  When ``fit=False`` (val / test),
        the previously stored parameters are re-used.

        Parameters
        ----------
        data : dict
            Must contain keys ``'x_D_t'``, ``'x_S_t'``, ``'u_S_opt'``,
            ``'x_S_next'``.
        fit : bool
            If ``True``, compute and store normalization parameters.

        Returns
        -------
        dict
            Normalized copy of the input data (non-array keys like
            ``'timestamps'`` are passed through unchanged).
        """
        feature_keys = ["x_D_t", "x_S_t", "u_S_opt", "x_S_next"]
        out = {}

        for key in data:
            if key not in feature_keys:
                out[key] = data[key].copy() if isinstance(data[key], np.ndarray) else data[key]
                continue

            arr = data[key]
            if fit:
                mean = arr.mean(axis=0)
                std = arr.std(axis=0)
                # Guard against zero std (constant columns)
                std = np.where(std == 0, 1.0, std)
                self.norm_params[key] = {"mean": mean, "std": std}

            params = self.norm_params[key]
            out[key] = (arr - params["mean"]) / params["std"]

        return out

    def inverse_normalize(self, key: str, arr: np.ndarray) -> np.ndarray:
        """Undo Z-score normalization for a single feature group.

        Parameters
        ----------
        key : str
            Feature group name (e.g. ``'u_S_opt'``).
        arr : np.ndarray
            Normalized array.

        Returns
        -------
        np.ndarray
            De-normalized array in original scale.
        """
        params = self.norm_params[key]
        return arr * params["std"] + params["mean"]

    # -----------------------------------------------------------------
    # Sequential split
    # -----------------------------------------------------------------
    @staticmethod
    def split_data(
        data: Dict[str, np.ndarray],
        train_ratio: float,
        val_ratio: float,
        test_ratio: float,
    ) -> Tuple[Dict[str, np.ndarray], Dict[str, np.ndarray], Dict[str, np.ndarray]]:
        """Split data sequentially (preserving temporal order).

        Parameters
        ----------
        data : dict
            Arrays to split — every value must have the same first axis.
        train_ratio, val_ratio, test_ratio : float
            Proportions summing to 1.0 (±1e-6 tolerance).

        Returns
        -------
        tuple[dict, dict, dict]
            ``(train_data, val_data, test_data)`` dictionaries.
        """
        total = sum([train_ratio, val_ratio, test_ratio])
        assert abs(total - 1.0) < 1e-6, (
            f"Ratios must sum to 1.0, got {total:.6f}"
        )

        # Determine N from any array in data
        first_key = next(k for k in data if isinstance(data[k], np.ndarray) and data[k].ndim >= 1)
        N = data[first_key].shape[0]

        train_end = int(round(N * train_ratio))
        val_end = int(round(N * (train_ratio + val_ratio)))

        train_data: Dict[str, np.ndarray] = {}
        val_data: Dict[str, np.ndarray] = {}
        test_data: Dict[str, np.ndarray] = {}

        for key, arr in data.items():
            if isinstance(arr, np.ndarray) and arr.ndim >= 1:
                train_data[key] = arr[:train_end].copy()
                val_data[key] = arr[train_end:val_end].copy()
                test_data[key] = arr[val_end:].copy()
            else:
                train_data[key] = arr
                val_data[key] = arr
                test_data[key] = arr

        return train_data, val_data, test_data

    # -----------------------------------------------------------------
    # DataLoader creation
    # -----------------------------------------------------------------
    @staticmethod
    def create_dataloaders(
        train_data: Dict[str, np.ndarray],
        val_data: Dict[str, np.ndarray],
        test_data: Dict[str, np.ndarray],
        batch_size: int,
    ) -> Tuple[DataLoader, DataLoader, DataLoader]:
        """Wrap split dictionaries in ``MotionCueingDataset`` + ``DataLoader``.

        Parameters
        ----------
        train_data, val_data, test_data : dict
            Must contain ``'x_D_t'``, ``'x_S_t'``, ``'u_S_opt'``,
            ``'x_S_next'``.
        batch_size : int
            Mini-batch size.

        Returns
        -------
        tuple[DataLoader, DataLoader, DataLoader]
            ``(train_loader, val_loader, test_loader)``.
        """
        def _make(d: dict, shuffle: bool) -> DataLoader:
            ds = MotionCueingDataset(
                x_D_t=d["x_D_t"],
                x_S_t=d["x_S_t"],
                u_S_opt=d["u_S_opt"],
                x_S_next=d["x_S_next"],
            )
            return DataLoader(ds, batch_size=batch_size, shuffle=shuffle, drop_last=False)

        train_loader = _make(train_data, shuffle=True)
        val_loader = _make(val_data, shuffle=False)
        test_loader = _make(test_data, shuffle=False)

        return train_loader, val_loader, test_loader

    # -----------------------------------------------------------------
    # Full pipeline
    # -----------------------------------------------------------------
    def prepare(
        self,
        csv_path: Optional[str] = None,
    ) -> Tuple[DataLoader, DataLoader, DataLoader, Dict[str, Dict[str, np.ndarray]]]:
        """Run the full pipeline: load → parse → noise → normalize → split → loaders.

        Parameters
        ----------
        csv_path : str, optional
            Path to CSV file.  Falls back to ``config['data']['csv_path']``.

        Returns
        -------
        tuple
            ``(train_loader, val_loader, test_loader, norm_params)``
            where ``norm_params`` is a dict of ``{key: {'mean': ..., 'std': ...}}``.
        """
        if csv_path is None:
            csv_path = self.data_cfg["csv_path"]

        # 1. Load CSV
        df = self.load_csv(csv_path)

        # 2. Parse into numpy arrays
        data = self.parse_tensors(df)

        # 3. Optional Gaussian noise on simulator state
        noise_std = self.data_cfg.get("noise_std", 0.0)
        if noise_std > 0:
            data["x_S_t"] = self.add_gaussian_noise(data["x_S_t"], noise_std)

        # 4. Sequential split (before normalization to avoid leakage)
        train_ratio = self.data_cfg.get("train_ratio", 0.7)
        val_ratio = self.data_cfg.get("val_ratio", 0.15)
        test_ratio = self.data_cfg.get("test_ratio", 0.15)

        train_data, val_data, test_data = self.split_data(
            data, train_ratio, val_ratio, test_ratio
        )

        # 5. Normalize — fit on train, transform val/test with same params
        if self.data_cfg.get("normalize", True):
            train_data = self.normalize(train_data, fit=True)
            val_data = self.normalize(val_data, fit=False)
            test_data = self.normalize(test_data, fit=False)

        # 6. Create DataLoaders
        batch_size = self.config.get("training", {}).get("batch_size", 64)
        train_loader, val_loader, test_loader = self.create_dataloaders(
            train_data, val_data, test_data, batch_size
        )

        return train_loader, val_loader, test_loader, self.norm_params
