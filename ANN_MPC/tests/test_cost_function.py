"""
Tests for ANN-MPC Cost Functions and LaTeX Parser
===================================================
Validates:
    - InconsistencyCost output shape, zero-error behaviour, and alpha effect
    - MSECost and WeightedMSECost correctness
    - CostFunctionFactory dispatch
    - LatexCostParser template matching and default formula parsing
    - Gradient flow through the cost functions
"""

import pytest
import torch
import torch.nn as nn

from src.cost_function import (
    CostFunctionFactory,
    InconsistencyCost,
    MSECost,
    WeightedMSECost,
)
from src.latex_parser import LatexCostParser, validate_latex


# =============================================================================
# HELPERS
# =============================================================================
BATCH_SIZE = 16
N_DOF = 3
STATE_DIM = 2 * N_DOF   # 6: positions (3) + velocities (3)
CONTROL_DIM = N_DOF      # 3: accelerations
DT = 0.01


def _make_batch(
    batch_size: int = BATCH_SIZE,
    requires_grad: bool = False,
    identical: bool = False,
) -> tuple[dict, dict, dict]:
    """
    Create a batch of dummy data with the correct shapes.

    Parameters
    ----------
    batch_size : int
        Number of samples in the batch.
    requires_grad : bool
        Whether prediction tensors require gradients.
    identical : bool
        If True, predictions == targets (for zero-error tests).

    Returns
    -------
    predictions, targets, state : dicts of Tensors
    """
    torch.manual_seed(42)

    x_S_next = torch.randn(batch_size, STATE_DIM)
    u_S_opt = torch.randn(batch_size, CONTROL_DIM)
    x_S_t = torch.randn(batch_size, STATE_DIM)

    if identical:
        x_S_next_pred = x_S_next.clone()
        u_S_pred = u_S_opt.clone()
    else:
        x_S_next_pred = torch.randn(batch_size, STATE_DIM)
        u_S_pred = torch.randn(batch_size, CONTROL_DIM)

    if requires_grad:
        x_S_next_pred = x_S_next_pred.requires_grad_(True)
        u_S_pred = u_S_pred.requires_grad_(True)

    predictions = {"x_S_next_pred": x_S_next_pred, "u_S_pred": u_S_pred}
    targets = {"x_S_next": x_S_next, "u_S_opt": u_S_opt}
    state = {"x_S_t": x_S_t}

    return predictions, targets, state


# =============================================================================
# INCONSISTENCY COST
# =============================================================================
class TestInconsistencyCost:
    """Tests for the default InconsistencyCost module."""

    def test_shape(self):
        """Output must be (scalar_loss, dict_with_4_keys)."""
        cost_fn = InconsistencyCost(alpha_weight=1.0, dt=DT)
        preds, targets, state = _make_batch()

        total, components = cost_fn(preds, targets, state)

        assert total.shape == (), "Total loss must be a scalar"
        assert total.ndim == 0
        assert set(components.keys()) == {
            "state_loss",
            "control_loss",
            "consistency_loss",
            "total_loss",
        }
        for key, val in components.items():
            assert val.shape == (), f"Component '{key}' must be scalar"

    def test_zero_error(self):
        """When predictions == targets, state & control losses ≈ 0."""
        cost_fn = InconsistencyCost(alpha_weight=1.0, dt=DT)
        preds, targets, state = _make_batch(identical=True)

        _, components = cost_fn(preds, targets, state)

        assert components["state_loss"].item() == pytest.approx(0.0, abs=1e-7)
        assert components["control_loss"].item() == pytest.approx(0.0, abs=1e-7)

    def test_alpha_weight_effect(self):
        """Higher α should increase total loss when physics is inconsistent."""
        preds, targets, state = _make_batch()

        cost_low = InconsistencyCost(alpha_weight=0.1, dt=DT)
        cost_high = InconsistencyCost(alpha_weight=10.0, dt=DT)

        loss_low, _ = cost_low(preds, targets, state)
        loss_high, _ = cost_high(preds, targets, state)

        assert loss_high.item() > loss_low.item(), (
            "Higher alpha must increase total loss for inconsistent predictions"
        )

    def test_positive_loss(self):
        """Loss must be non-negative for any input."""
        cost_fn = InconsistencyCost(alpha_weight=0.5, dt=DT)
        preds, targets, state = _make_batch()

        total, _ = cost_fn(preds, targets, state)
        assert total.item() >= 0.0

    def test_buffer_registration(self):
        """mat_A and mat_B must be registered as non-parameter buffers."""
        cost_fn = InconsistencyCost(alpha_weight=1.0, dt=DT, n_dof=3)
        buffer_names = [name for name, _ in cost_fn.named_buffers()]
        assert "mat_A" in buffer_names
        assert "mat_B" in buffer_names
        # Buffers should NOT appear in parameters
        param_names = [name for name, _ in cost_fn.named_parameters()]
        assert "mat_A" not in param_names
        assert "mat_B" not in param_names

    def test_matrix_shapes(self):
        """A and B matrices must have the correct dimensions."""
        cost_fn = InconsistencyCost(alpha_weight=1.0, dt=DT, n_dof=3)
        assert cost_fn.mat_A.shape == (6, 6)
        assert cost_fn.mat_B.shape == (6, 3)


# =============================================================================
# MSE COST
# =============================================================================
class TestMSECost:
    """Tests for the simple MSECost module."""

    def test_computes_correctly(self):
        """MSE must equal manual computation."""
        cost_fn = MSECost()
        preds, targets, state = _make_batch()

        total, components = cost_fn(preds, targets, state)

        expected_state = (
            (preds["x_S_next_pred"] - targets["x_S_next"]) ** 2
        ).mean()
        expected_control = (
            (preds["u_S_pred"] - targets["u_S_opt"]) ** 2
        ).mean()
        expected_total = expected_state + expected_control

        assert total.item() == pytest.approx(expected_total.item(), rel=1e-5)
        assert components["state_loss"].item() == pytest.approx(
            expected_state.item(), rel=1e-5
        )
        assert components["control_loss"].item() == pytest.approx(
            expected_control.item(), rel=1e-5
        )

    def test_zero_when_identical(self):
        """MSE must be zero when predictions match targets exactly."""
        cost_fn = MSECost()
        preds, targets, state = _make_batch(identical=True)

        total, _ = cost_fn(preds, targets, state)
        assert total.item() == pytest.approx(0.0, abs=1e-7)


# =============================================================================
# WEIGHTED MSE COST
# =============================================================================
class TestWeightedMSECost:
    """Tests for the WeightedMSECost module."""

    def test_weights_affect_loss(self):
        """Non-uniform weights must produce different loss than uniform."""
        preds, targets, state = _make_batch()

        uniform = WeightedMSECost(
            state_weights=[1.0] * STATE_DIM,
            control_weights=[1.0] * CONTROL_DIM,
        )
        weighted = WeightedMSECost(
            state_weights=[2.0, 0.5, 1.0, 2.0, 0.5, 1.0],
            control_weights=[3.0, 1.0, 0.5],
        )

        loss_uniform, _ = uniform(preds, targets, state)
        loss_weighted, _ = weighted(preds, targets, state)

        # With different weights the losses should generally differ
        assert loss_uniform.item() != pytest.approx(
            loss_weighted.item(), rel=1e-3
        ), "Weights should change the loss value"

    def test_unit_weights_equal_mse(self):
        """With all-ones weights, WeightedMSECost should match MSECost."""
        preds, targets, state = _make_batch()

        mse_fn = MSECost()
        weighted_fn = WeightedMSECost(
            state_weights=[1.0] * STATE_DIM,
            control_weights=[1.0] * CONTROL_DIM,
        )

        loss_mse, _ = mse_fn(preds, targets, state)
        loss_weighted, _ = weighted_fn(preds, targets, state)

        assert loss_mse.item() == pytest.approx(
            loss_weighted.item(), rel=1e-5
        )

    def test_no_weights_defaults(self):
        """Without weights, should still compute valid loss (unweighted)."""
        cost_fn = WeightedMSECost()
        preds, targets, state = _make_batch()
        total, components = cost_fn(preds, targets, state)
        assert total.item() >= 0.0
        assert "total_loss" in components


# =============================================================================
# COST FUNCTION FACTORY
# =============================================================================
class TestCostFunctionFactory:
    """Tests for the CostFunctionFactory dispatch logic."""

    def test_create_inconsistency(self):
        """Factory must return InconsistencyCost for type='inconsistency'."""
        config = {
            "cost_function": {
                "type": "inconsistency",
                "alpha_weight": 0.5,
            },
            "simulator": {"dt": 0.01},
        }
        cost_fn = CostFunctionFactory.create(config)
        assert isinstance(cost_fn, InconsistencyCost)
        assert cost_fn.alpha_weight == 0.5

    def test_create_mse(self):
        """Factory must return MSECost for type='mse'."""
        config = {"cost_function": {"type": "mse"}}
        cost_fn = CostFunctionFactory.create(config)
        assert isinstance(cost_fn, MSECost)

    def test_create_weighted_mse(self):
        """Factory must return WeightedMSECost for type='weighted_mse'."""
        config = {
            "cost_function": {
                "type": "weighted_mse",
                "component_weights": {
                    "state": [1.0, 2.0, 1.0, 1.0, 2.0, 1.0],
                    "control": [1.0, 1.0, 1.0],
                },
            },
        }
        cost_fn = CostFunctionFactory.create(config)
        assert isinstance(cost_fn, WeightedMSECost)

    def test_create_latex(self):
        """Factory must accept type='latex' with a recognised expression."""
        config = {
            "cost_function": {
                "type": "latex",
                "latex": r"\sum (x_{t+1} - \hat{x}_{t+1})^2 + (u_{t} - \hat{u}_{t})^2",
                "alpha_weight": 1.0,
                "dt": 0.01,
            },
        }
        cost_fn = CostFunctionFactory.create(config)
        assert isinstance(cost_fn, nn.Module)

        # Must be callable on dummy data
        preds, targets, state = _make_batch()
        total, components = cost_fn(preds, targets, state)
        assert total.shape == ()

    def test_unknown_type_raises(self):
        """Factory must raise ValueError for unknown type."""
        config = {"cost_function": {"type": "unknown_type"}}
        with pytest.raises(ValueError, match="Unknown cost function type"):
            CostFunctionFactory.create(config)

    def test_latex_missing_expression_raises(self):
        """Factory must raise ValueError when latex key is empty."""
        config = {"cost_function": {"type": "latex", "latex": ""}}
        with pytest.raises(ValueError, match="requires a 'latex' key"):
            CostFunctionFactory.create(config)

    def test_default_type_is_inconsistency(self):
        """When type is not specified, should default to inconsistency."""
        config = {"cost_function": {}, "simulator": {"dt": 0.01}}
        cost_fn = CostFunctionFactory.create(config)
        assert isinstance(cost_fn, InconsistencyCost)


# =============================================================================
# LATEX PARSER – TEMPLATE MATCHING
# =============================================================================
class TestLatexParserTemplateMatching:
    """Tests for LatexCostParser template detection."""

    def setup_method(self):
        self.parser = LatexCostParser()

    def test_inconsistency_template(self):
        """Expressions with sum, x_{t+1}, hat, u_{t} → inconsistency."""
        latex = (
            r"\sum_{t=0}^{N} (x_{t+1} - \hat{x}_{t+1})^2 "
            r"+ (u_{t} - \hat{u}_{t})^2"
        )
        assert self.parser._match_template(latex) == "inconsistency"

    def test_rmse_template_explicit(self):
        """Explicit 'RMSE' keyword should match rmse template."""
        assert self.parser._match_template("RMSE") == "rmse"

    def test_rmse_template_sqrt_frac(self):
        r"""\\sqrt{\\frac{1}{N} ...} should match rmse template."""
        latex = r"\sqrt{\frac{1}{N} \sum (x - y)^2}"
        assert self.parser._match_template(latex) == "rmse"

    def test_false_cue_template(self):
        r"""\\max with threshold should match false_cue template."""
        latex = r"\max(|e| - \epsilon_{threshold}, 0)"
        assert self.parser._match_template(latex) == "false_cue"

    def test_mse_template(self):
        """Simple squared-error pattern should match mse template."""
        latex = r"(x - y)^2"
        assert self.parser._match_template(latex) == "mse"

    def test_unknown_returns_none(self):
        """Unrecognised expressions should return None."""
        assert self.parser._match_template("hello world") is None

    def test_mse_template_with_hat(self):
        """sum + hat (without full inconsistency markers) → mse."""
        latex = r"\sum (\hat{y} - y)^2"
        # Has sum and hat but not x_{t+1} AND u_{t} → falls to mse
        result = self.parser._match_template(latex)
        assert result == "mse"


# =============================================================================
# LATEX PARSER – DEFAULT FORMULA
# =============================================================================
class TestLatexParserDefaultFormula:
    """Test parsing the default inconsistency formula from the spec."""

    def test_parse_default_formula(self):
        """The standard specification formula must parse and execute."""
        parser = LatexCostParser()
        latex = (
            r"\sum (x_{t+1} - \hat{x}_{t+1})^2 "
            r"+ \sum (u_{t} - \hat{u}_{t})^2 "
            r"+ \alpha \sum (A x_t + B \hat{u}_{t} - \hat{x}_{t+1})^2"
        )
        loss_fn = parser.parse(latex)
        assert callable(loss_fn)

        # Execute with dummy data
        preds, targets, state = _make_batch()
        params = {"alpha_weight": 1.0, "dt": DT, "n_dof": N_DOF}
        loss = loss_fn(preds, targets, state, params)

        assert loss.shape == (), "Loss must be a scalar"
        assert loss.item() >= 0.0

    def test_parse_simple_mse(self):
        """A simple MSE formula should parse successfully."""
        parser = LatexCostParser()
        loss_fn = parser.parse(r"(x - \hat{x})^2")
        assert callable(loss_fn)

    def test_validate_latex_valid(self):
        """validate_latex returns (True, ...) for valid expressions."""
        ok, msg = validate_latex(
            r"\sum (x_{t+1} - \hat{x}_{t+1})^2 + (u_{t} - \hat{u}_{t})^2"
        )
        assert ok is True
        assert "inconsistency" in msg.lower()

    def test_validate_latex_unknown(self):
        """validate_latex handles unrecognised patterns gracefully."""
        ok, msg = validate_latex("just plain text with no math")
        # May fail at symbolic stage or return False – either is acceptable
        assert isinstance(ok, bool)
        assert isinstance(msg, str)


# =============================================================================
# GRADIENT FLOW
# =============================================================================
class TestGradientFlow:
    """Verify that gradients propagate correctly through cost functions."""

    def test_gradient_flow_inconsistency(self):
        """Gradients must flow through InconsistencyCost to predictions."""
        cost_fn = InconsistencyCost(alpha_weight=1.0, dt=DT)
        preds, targets, state = _make_batch(requires_grad=True)

        total, _ = cost_fn(preds, targets, state)
        total.backward()

        assert preds["x_S_next_pred"].grad is not None, (
            "Gradient must propagate to x_S_next_pred"
        )
        assert preds["u_S_pred"].grad is not None, (
            "Gradient must propagate to u_S_pred"
        )
        # Gradients should not be all-zero
        assert preds["x_S_next_pred"].grad.abs().sum().item() > 0
        assert preds["u_S_pred"].grad.abs().sum().item() > 0

    def test_gradient_flow_mse(self):
        """Gradients must flow through MSECost."""
        cost_fn = MSECost()
        preds, targets, state = _make_batch(requires_grad=True)

        total, _ = cost_fn(preds, targets, state)
        total.backward()

        assert preds["x_S_next_pred"].grad is not None
        assert preds["u_S_pred"].grad is not None

    def test_gradient_flow_weighted_mse(self):
        """Gradients must flow through WeightedMSECost."""
        cost_fn = WeightedMSECost(
            state_weights=[1.0, 2.0, 0.5, 1.0, 2.0, 0.5],
            control_weights=[1.0, 1.0, 1.0],
        )
        preds, targets, state = _make_batch(requires_grad=True)

        total, _ = cost_fn(preds, targets, state)
        total.backward()

        assert preds["x_S_next_pred"].grad is not None
        assert preds["u_S_pred"].grad is not None
        assert preds["x_S_next_pred"].grad.abs().sum().item() > 0

    def test_gradient_magnitude_scales_with_alpha(self):
        """
        Higher alpha should produce larger gradients on u_S_pred
        (since u_S_pred appears in the consistency term).
        """
        preds_low, targets, state = _make_batch(requires_grad=True)
        preds_high, _, _ = _make_batch(requires_grad=True)
        # Make both sets use the same values
        preds_high["x_S_next_pred"].data.copy_(
            preds_low["x_S_next_pred"].data
        )
        preds_high["u_S_pred"].data.copy_(preds_low["u_S_pred"].data)

        cost_low = InconsistencyCost(alpha_weight=0.1, dt=DT)
        cost_high = InconsistencyCost(alpha_weight=10.0, dt=DT)

        loss_low, _ = cost_low(preds_low, targets, state)
        loss_low.backward()

        loss_high, _ = cost_high(preds_high, targets, state)
        loss_high.backward()

        grad_norm_low = preds_low["u_S_pred"].grad.norm().item()
        grad_norm_high = preds_high["u_S_pred"].grad.norm().item()

        assert grad_norm_high > grad_norm_low, (
            "Higher alpha must produce larger gradients on u_S_pred"
        )
