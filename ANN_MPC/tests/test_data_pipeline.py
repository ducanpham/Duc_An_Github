"""
Tests for ``src.data_pipeline`` — ANN-MPC Motion Cueing Algorithm
==================================================================
Covers:
    - CSV loading with whitespace-stripped columns
    - Tensor parsing shapes (N-1 due to time-shift)
    - Gaussian noise statistics
    - Z-score normalization properties
    - Sequential (non-shuffled) train/val/test splitting
    - MotionCueingDataset __getitem__ / __len__
    - Full end-to-end pipeline from CSV to DataLoaders
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import torch

from src.data_pipeline import DataPipeline, MotionCueingDataset
from src.utils import CSV_COLUMNS


# ============================================================================
# Helpers
# ============================================================================
def _all_csv_columns() -> list[str]:
    """Return the full flat list of CSV column names in canonical order."""
    cols: list[str] = []
    for group in ("timestamp", "x_D_t", "x_S_t", "u_S_opt"):
        cols.extend(CSV_COLUMNS[group])
    return cols


def _make_dataframe(n_rows: int = 100, rng: np.random.Generator | None = None) -> pd.DataFrame:
    """Create a DataFrame with the correct columns and random data."""
    if rng is None:
        rng = np.random.default_rng(42)

    cols = _all_csv_columns()
    data = {}
    for col in cols:
        if col == "timestamp":
            data[col] = np.arange(n_rows, dtype=np.float64) * 0.01
        else:
            data[col] = rng.standard_normal(n_rows)
    return pd.DataFrame(data)


def _make_csv(tmp_path, n_rows: int = 100, add_whitespace: bool = False) -> str:
    """Write a temporary CSV and return its path."""
    df = _make_dataframe(n_rows)
    if add_whitespace:
        df.columns = [f"  {c}  " for c in df.columns]
    csv_path = str(tmp_path / "test_data.csv")
    df.to_csv(csv_path, index=False)
    return csv_path


def _default_config() -> dict:
    """Minimal configuration dict for DataPipeline."""
    return {
        "data": {
            "csv_path": "",
            "train_ratio": 0.7,
            "val_ratio": 0.15,
            "test_ratio": 0.15,
            "noise_std": 0.0,
            "normalize": True,
        },
        "training": {
            "batch_size": 16,
        },
    }


# ============================================================================
# Tests
# ============================================================================
class TestCSVLoading:
    """Tests for ``DataPipeline.load_csv``."""

    def test_csv_loading_basic(self, tmp_path):
        """Load a well-formed CSV with 100 rows and verify shape."""
        csv_path = _make_csv(tmp_path, n_rows=100)
        pipeline = DataPipeline(_default_config())

        df = pipeline.load_csv(csv_path)
        assert df.shape[0] == 100
        assert set(_all_csv_columns()).issubset(set(df.columns))

    def test_csv_loading_strips_whitespace(self, tmp_path):
        """Column names with surrounding whitespace are stripped."""
        csv_path = _make_csv(tmp_path, n_rows=10, add_whitespace=True)
        pipeline = DataPipeline(_default_config())

        df = pipeline.load_csv(csv_path)
        for col in _all_csv_columns():
            assert col in df.columns, f"Column '{col}' not found after stripping"


class TestTensorParsing:
    """Tests for ``DataPipeline.parse_tensors``."""

    def test_shapes_after_parsing(self):
        """After time-shift, all arrays should have N-1 rows."""
        N = 100
        df = _make_dataframe(n_rows=N)
        pipeline = DataPipeline(_default_config())
        parsed = pipeline.parse_tensors(df)

        expected_len = N - 1
        assert parsed["x_D_t"].shape == (expected_len, 6)
        assert parsed["x_S_t"].shape == (expected_len, 6)
        assert parsed["u_S_opt"].shape == (expected_len, 3)
        assert parsed["x_S_next"].shape == (expected_len, 6)
        assert parsed["timestamps"].shape[0] == expected_len

    def test_x_S_next_is_shifted(self):
        """x_S_next[i] should equal the original x_S_t[i+1]."""
        N = 50
        df = _make_dataframe(n_rows=N)
        pipeline = DataPipeline(_default_config())

        original_x_S = df[CSV_COLUMNS["x_S_t"]].values.astype(np.float64)
        parsed = pipeline.parse_tensors(df)

        np.testing.assert_array_almost_equal(
            parsed["x_S_next"],
            original_x_S[1:],
        )


class TestGaussianNoise:
    """Tests for ``DataPipeline.add_gaussian_noise``."""

    def test_noise_changes_data(self):
        """Output should differ from input when σ > 0."""
        rng = np.random.default_rng(0)
        x = rng.standard_normal((200, 6))

        np.random.seed(99)
        noisy = DataPipeline.add_gaussian_noise(x, noise_std=0.5)
        assert not np.allclose(x, noisy), "Noise did not change data"

    def test_noise_magnitude(self):
        """Empirical std of the noise should be close to the specified σ."""
        sigma = 0.1
        rng = np.random.default_rng(7)
        x = np.zeros((50_000, 6))

        np.random.seed(7)
        noisy = DataPipeline.add_gaussian_noise(x, noise_std=sigma)
        diff = noisy - x

        empirical_std = diff.std(axis=0)
        np.testing.assert_allclose(empirical_std, sigma, atol=0.01)

    def test_noise_zero_std(self):
        """With σ=0 the output should equal the input."""
        rng = np.random.default_rng(1)
        x = rng.standard_normal((100, 6))
        noisy = DataPipeline.add_gaussian_noise(x, noise_std=0.0)
        np.testing.assert_array_equal(x, noisy)


class TestNormalization:
    """Tests for ``DataPipeline.normalize``."""

    def _sample_data(self, n: int = 1000) -> dict:
        rng = np.random.default_rng(42)
        return {
            "x_D_t": rng.standard_normal((n, 6)) * 10 + 5,
            "x_S_t": rng.standard_normal((n, 6)) * 3 - 2,
            "u_S_opt": rng.standard_normal((n, 3)) * 7 + 1,
            "x_S_next": rng.standard_normal((n, 6)) * 3 - 2,
            "timestamps": np.arange(n, dtype=np.float64),
        }

    def test_normalized_mean_std(self):
        """Normalized training data should have ~0 mean and ~1 std."""
        pipeline = DataPipeline(_default_config())
        data = self._sample_data(5000)
        normed = pipeline.normalize(data, fit=True)

        for key in ["x_D_t", "x_S_t", "u_S_opt", "x_S_next"]:
            np.testing.assert_allclose(normed[key].mean(axis=0), 0.0, atol=0.05)
            np.testing.assert_allclose(normed[key].std(axis=0), 1.0, atol=0.05)

    def test_normalize_fit_false_reuses_params(self):
        """fit=False should use previously stored params, not recompute."""
        pipeline = DataPipeline(_default_config())
        train = self._sample_data(500)
        val = self._sample_data(200)

        pipeline.normalize(train, fit=True)
        stored_mean = pipeline.norm_params["x_D_t"]["mean"].copy()
        stored_std = pipeline.norm_params["x_D_t"]["std"].copy()

        pipeline.normalize(val, fit=False)

        np.testing.assert_array_equal(pipeline.norm_params["x_D_t"]["mean"], stored_mean)
        np.testing.assert_array_equal(pipeline.norm_params["x_D_t"]["std"], stored_std)

    def test_inverse_normalize_roundtrip(self):
        """inverse_normalize(normalize(x)) ≈ x."""
        pipeline = DataPipeline(_default_config())
        data = self._sample_data(300)
        original_u = data["u_S_opt"].copy()

        pipeline.normalize(data, fit=True)
        recovered = pipeline.inverse_normalize(
            "u_S_opt",
            (original_u - pipeline.norm_params["u_S_opt"]["mean"])
            / pipeline.norm_params["u_S_opt"]["std"],
        )
        np.testing.assert_allclose(recovered, original_u, atol=1e-10)


class TestSequentialSplit:
    """Tests for ``DataPipeline.split_data``."""

    def test_split_sizes(self):
        """Sum of split sizes should equal total size."""
        N = 100
        rng = np.random.default_rng(0)
        data = {
            "x_D_t": rng.standard_normal((N, 6)),
            "x_S_t": rng.standard_normal((N, 6)),
            "u_S_opt": rng.standard_normal((N, 3)),
            "x_S_next": rng.standard_normal((N, 6)),
            "timestamps": np.arange(N, dtype=np.float64),
        }

        train, val, test = DataPipeline.split_data(data, 0.7, 0.15, 0.15)

        total = train["x_D_t"].shape[0] + val["x_D_t"].shape[0] + test["x_D_t"].shape[0]
        assert total == N

    def test_split_preserves_order(self):
        """Data within each split should be in original sequential order."""
        N = 200
        rng = np.random.default_rng(0)
        timestamps = np.arange(N, dtype=np.float64)
        data = {
            "x_D_t": rng.standard_normal((N, 6)),
            "x_S_t": rng.standard_normal((N, 6)),
            "u_S_opt": rng.standard_normal((N, 3)),
            "x_S_next": rng.standard_normal((N, 6)),
            "timestamps": timestamps,
        }

        train, val, test = DataPipeline.split_data(data, 0.7, 0.15, 0.15)

        # Timestamps must be strictly increasing within each split
        for name, split in [("train", train), ("val", val), ("test", test)]:
            ts = split["timestamps"]
            assert np.all(np.diff(ts) > 0), f"{name} timestamps not sequential"

        # Splits must be contiguous: train end < val start < test start
        assert train["timestamps"][-1] < val["timestamps"][0]
        assert val["timestamps"][-1] < test["timestamps"][0]

    def test_split_ratios_approximate(self):
        """Split sizes should be approximately proportional to ratios."""
        N = 1000
        rng = np.random.default_rng(0)
        data = {
            "x_D_t": rng.standard_normal((N, 6)),
            "x_S_t": rng.standard_normal((N, 6)),
            "u_S_opt": rng.standard_normal((N, 3)),
            "x_S_next": rng.standard_normal((N, 6)),
            "timestamps": np.arange(N, dtype=np.float64),
        }

        train, val, test = DataPipeline.split_data(data, 0.7, 0.15, 0.15)

        assert abs(train["x_D_t"].shape[0] - 700) <= 1
        assert abs(val["x_D_t"].shape[0] - 150) <= 1
        assert abs(test["x_D_t"].shape[0] - 150) <= 1


class TestMotionCueingDataset:
    """Tests for ``MotionCueingDataset``."""

    def test_dataset_len(self):
        N = 50
        rng = np.random.default_rng(0)
        ds = MotionCueingDataset(
            x_D_t=rng.standard_normal((N, 6)),
            x_S_t=rng.standard_normal((N, 6)),
            u_S_opt=rng.standard_normal((N, 3)),
            x_S_next=rng.standard_normal((N, 6)),
        )
        assert len(ds) == N

    def test_dataset_getitem_types_and_shapes(self):
        """Each sample should be a dict of float32 tensors with correct shapes."""
        N = 30
        rng = np.random.default_rng(0)
        ds = MotionCueingDataset(
            x_D_t=rng.standard_normal((N, 6)),
            x_S_t=rng.standard_normal((N, 6)),
            u_S_opt=rng.standard_normal((N, 3)),
            x_S_next=rng.standard_normal((N, 6)),
        )

        sample = ds[0]
        assert isinstance(sample, dict)
        assert set(sample.keys()) == {"x_D_t", "x_S_t", "u_S_opt", "x_S_next"}

        assert sample["x_D_t"].shape == (6,)
        assert sample["x_S_t"].shape == (6,)
        assert sample["u_S_opt"].shape == (3,)
        assert sample["x_S_next"].shape == (6,)

        for key in sample:
            assert sample[key].dtype == torch.float32, f"{key} is not float32"

    def test_dataset_values_match(self):
        """Dataset tensors should match the original numpy values."""
        N = 10
        rng = np.random.default_rng(0)
        x_D = rng.standard_normal((N, 6))
        x_S = rng.standard_normal((N, 6))
        u = rng.standard_normal((N, 3))
        x_next = rng.standard_normal((N, 6))

        ds = MotionCueingDataset(x_D_t=x_D, x_S_t=x_S, u_S_opt=u, x_S_next=x_next)

        for i in [0, 5, N - 1]:
            sample = ds[i]
            np.testing.assert_allclose(sample["x_D_t"].numpy(), x_D[i].astype(np.float32), atol=1e-6)
            np.testing.assert_allclose(sample["u_S_opt"].numpy(), u[i].astype(np.float32), atol=1e-6)


class TestFullPipeline:
    """End-to-end test: CSV → DataLoaders."""

    def test_full_pipeline(self, tmp_path):
        """Run ``prepare()`` from a temp CSV and validate the loaders."""
        N = 200
        csv_path = _make_csv(tmp_path, n_rows=N)

        cfg = _default_config()
        cfg["data"]["csv_path"] = csv_path
        cfg["data"]["noise_std"] = 0.01
        cfg["data"]["normalize"] = True
        cfg["training"]["batch_size"] = 32

        pipeline = DataPipeline(cfg)
        train_loader, val_loader, test_loader, norm_params = pipeline.prepare(csv_path)

        # After time-shift N becomes N-1 = 199
        effective_N = N - 1
        total_samples = (
            len(train_loader.dataset)
            + len(val_loader.dataset)
            + len(test_loader.dataset)
        )
        assert total_samples == effective_N

        # Verify normalization params were stored
        for key in ["x_D_t", "x_S_t", "u_S_opt", "x_S_next"]:
            assert key in norm_params
            assert "mean" in norm_params[key]
            assert "std" in norm_params[key]

        # Draw a batch and check types/shapes
        batch = next(iter(train_loader))
        assert batch["x_D_t"].dtype == torch.float32
        assert batch["x_D_t"].shape[1] == 6
        assert batch["u_S_opt"].shape[1] == 3

    def test_full_pipeline_no_normalize(self, tmp_path):
        """Pipeline works with normalization disabled."""
        csv_path = _make_csv(tmp_path, n_rows=50)

        cfg = _default_config()
        cfg["data"]["normalize"] = False
        cfg["data"]["noise_std"] = 0.0

        pipeline = DataPipeline(cfg)
        train_loader, val_loader, test_loader, norm_params = pipeline.prepare(csv_path)

        assert len(norm_params) == 0
        total = (
            len(train_loader.dataset)
            + len(val_loader.dataset)
            + len(test_loader.dataset)
        )
        assert total == 49  # 50 - 1

    def test_full_pipeline_batch_iteration(self, tmp_path):
        """All batches from each loader can be iterated without error."""
        csv_path = _make_csv(tmp_path, n_rows=100)

        cfg = _default_config()
        cfg["training"]["batch_size"] = 8

        pipeline = DataPipeline(cfg)
        train_loader, val_loader, test_loader, _ = pipeline.prepare(csv_path)

        for loader_name, loader in [("train", train_loader), ("val", val_loader), ("test", test_loader)]:
            count = 0
            for batch in loader:
                count += batch["x_D_t"].shape[0]
            assert count == len(loader.dataset), f"{loader_name} batch count mismatch"
