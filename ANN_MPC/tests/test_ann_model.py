"""
Tests for src.ann_model — ANN-MPC MLP model
=============================================
Run with:  ``pytest tests/test_ann_model.py -v``
"""

from __future__ import annotations

import os

import pytest
import torch
import torch.nn as nn

from src.ann_model import (
    ANNMPCModel,
    count_parameters,
    get_activation,
    model_summary,
)


# =============================================================================
# HELPER: minimal config builder
# =============================================================================
def _make_config(
    *,
    input_dim_xD: int = 6,
    input_dim_xS: int = 6,
    output_dim_xS_next: int = 6,
    output_dim_uS: int = 3,
    hidden_size: int = 64,
    num_hidden_layers: int = 3,
    activation: str = "tanh",
    dropout: float = 0.0,
    prediction_horizon: int = 1,
) -> dict:
    """Build a minimal config dict suitable for ``ANNMPCModel``."""
    return {
        "model": {
            "input_dim_xD": input_dim_xD,
            "input_dim_xS": input_dim_xS,
            "output_dim_xS_next": output_dim_xS_next,
            "output_dim_uS": output_dim_uS,
            "hidden_size": hidden_size,
            "num_hidden_layers": num_hidden_layers,
            "activation": activation,
            "dropout": dropout,
            "prediction_horizon": prediction_horizon,
        }
    }


# =============================================================================
# TESTS
# =============================================================================


class TestModelCreation:
    """Basic construction tests."""

    def test_model_creation(self) -> None:
        """Model with default config is a valid nn.Module."""
        config = _make_config()
        model = ANNMPCModel(config)

        assert isinstance(model, nn.Module)
        assert hasattr(model, "network")
        assert isinstance(model.network, nn.Sequential)


class TestForwardShapes:
    """Output tensor shape tests for single- and multi-horizon modes."""

    def test_forward_shape(self) -> None:
        """Single-step horizon: x_S_next_pred=(B,6), u_S_pred=(B,3)."""
        config = _make_config(prediction_horizon=1)
        model = ANNMPCModel(config)
        model.eval()

        batch = 32
        x_D = torch.randn(batch, 6)
        x_S = torch.randn(batch, 6)

        out = model(x_D, x_S)

        assert out["x_S_next_pred"].shape == (batch, 6)
        assert out["u_S_pred"].shape == (batch, 3)

    def test_forward_multi_horizon(self) -> None:
        """Multi-step horizon=3: shapes include horizon dimension."""
        horizon = 3
        config = _make_config(prediction_horizon=horizon)
        model = ANNMPCModel(config)
        model.eval()

        batch = 32
        x_D = torch.randn(batch, 6)
        x_S = torch.randn(batch, 6)

        out = model(x_D, x_S)

        assert out["x_S_next_pred"].shape == (batch, horizon, 6)
        assert out["u_S_pred"].shape == (batch, horizon, 3)


class TestActivations:
    """Verify all supported activation functions."""

    @pytest.mark.parametrize(
        "act_name, expected_type",
        [
            ("tanh", nn.Tanh),
            ("relu", nn.ReLU),
            ("leaky_relu", nn.LeakyReLU),
            ("elu", nn.ELU),
            ("sigmoid", nn.Sigmoid),
        ],
    )
    def test_activation_selection(
        self, act_name: str, expected_type: type
    ) -> None:
        """get_activation returns the correct module type."""
        act = get_activation(act_name)
        assert isinstance(act, expected_type)

    def test_activation_invalid(self) -> None:
        """Unknown activation name raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported activation"):
            get_activation("swish_nonexistent")

    @pytest.mark.parametrize("act_name", ["tanh", "relu", "elu"])
    def test_model_with_activation(self, act_name: str) -> None:
        """Model can be built and run with each supported activation."""
        config = _make_config(activation=act_name)
        model = ANNMPCModel(config)
        out = model(torch.randn(4, 6), torch.randn(4, 6))
        assert out["x_S_next_pred"].shape == (4, 6)


class TestXavierInit:
    """Ensure Xavier uniform initialisation has been applied."""

    def test_xavier_init(self) -> None:
        """Weights of Linear layers are not all zeros after init."""
        config = _make_config()
        model = ANNMPCModel(config)

        for module in model.network.modules():
            if isinstance(module, nn.Linear):
                # After Xavier init the weights must NOT be all zero
                assert not torch.all(module.weight == 0.0), (
                    "Weight matrix is all zeros — Xavier init likely not applied."
                )
                # Biases are explicitly zeroed
                if module.bias is not None:
                    assert torch.all(module.bias == 0.0)


class TestGradientFlow:
    """Verify that gradients propagate through every layer."""

    def test_gradient_flow(self) -> None:
        """After a backward pass every Linear weight should have a gradient."""
        config = _make_config()
        model = ANNMPCModel(config)
        model.train()

        x_D = torch.randn(8, 6)
        x_S = torch.randn(8, 6)
        out = model(x_D, x_S)

        # Simple scalar loss
        loss = out["x_S_next_pred"].sum() + out["u_S_pred"].sum()
        loss.backward()

        for name, param in model.named_parameters():
            assert param.grad is not None, (
                f"Parameter '{name}' has no gradient."
            )
            assert not torch.all(param.grad == 0.0), (
                f"Parameter '{name}' gradient is all zeros."
            )


class TestParameterCount:
    """Utility function ``count_parameters``."""

    def test_parameter_count(self) -> None:
        """count_parameters returns a positive integer."""
        config = _make_config()
        model = ANNMPCModel(config)
        n = count_parameters(model)

        assert isinstance(n, int)
        assert n > 0

    def test_parameter_count_known(self) -> None:
        """Verify exact count for a tiny model with known architecture."""
        config = _make_config(
            hidden_size=16,
            num_hidden_layers=1,
            dropout=0.0,
            prediction_horizon=1,
        )
        model = ANNMPCModel(config)

        # input layer:  12*16 + 16 = 208
        # output layer: 16*9  + 9  = 153
        # total = 361
        expected = (12 * 16 + 16) + (16 * 9 + 9)
        assert count_parameters(model) == expected


class TestONNXExport:
    """ONNX export creates a valid file."""

    def test_onnx_export(self, tmp_path) -> None:
        """Exported ONNX file exists and has non-zero size."""
        config = _make_config()
        model = ANNMPCModel(config)

        onnx_file = str(tmp_path / "test_model.onnx")
        model.export_onnx(onnx_file, device="cpu")

        assert os.path.isfile(onnx_file)
        assert os.path.getsize(onnx_file) > 0


class TestModelSummary:
    """Human-readable summary string."""

    def test_model_summary(self) -> None:
        """model_summary returns a non-empty string with key info."""
        config = _make_config()
        model = ANNMPCModel(config)
        summary = model_summary(model, config)

        assert isinstance(summary, str)
        assert len(summary) > 0
        assert "ANN-MPC Model Summary" in summary
        assert "Trainable params" in summary
        assert "Hidden size" in summary

    def test_model_summary_horizon(self) -> None:
        """Summary reflects the configured prediction horizon."""
        config = _make_config(prediction_horizon=5)
        model = ANNMPCModel(config)
        summary = model_summary(model, config)

        assert "Prediction horizon" in summary
        assert "5" in summary
