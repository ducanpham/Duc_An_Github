"""
Cost Functions for ANN-MPC Motion Cueing Algorithm
====================================================
Provides configurable PyTorch ``nn.Module`` loss functions used during
training the ANN surrogate of the MPC controller.

Included cost functions:

- :class:`InconsistencyCost` – default physics-informed loss with state,
  control, and dynamics-consistency terms.
- :class:`MSECost` – simple mean-squared-error on state + control.
- :class:`WeightedMSECost` – per-component weighted MSE.
- :class:`CostFunctionFactory` – creates cost modules from config dicts.

The **InconsistencyCost** implements:

.. math::
    \\mathcal{L} = \\|x^S_{t+1} - \\hat{x}^S_{t+1}\\|^2
                 + \\|u^S_t - \\hat{u}^S_t\\|^2
                 + \\alpha \\|A\\,x^S_t + B\\,\\hat{u}^S_t - \\hat{x}^S_{t+1}\\|^2
"""

from __future__ import annotations

import logging
from typing import Any

import torch
import torch.nn as nn
import torch.nn.functional as F

from src.utils import build_double_integrator

logger = logging.getLogger(__name__)


# =============================================================================
# INCONSISTENCY COST (DEFAULT)
# =============================================================================
class InconsistencyCost(nn.Module):
    """
    Physics-informed inconsistency cost function.

    Three additive terms:

    1. **State loss** – MSE between ground-truth next state and ANN prediction.
    2. **Control loss** – MSE between optimal control and ANN prediction.
    3. **Consistency loss** – MSE between the double-integrator physics
       prediction ``A x_t + B û_t`` and the ANN next-state prediction,
       weighted by ``alpha_weight``.

    Parameters
    ----------
    alpha_weight : float
        Penalty multiplier for the consistency term.
    dt : float
        Sampling period (seconds) used to build the double-integrator matrices.
    n_dof : int
        Number of translational degrees of freedom (default 3 → x, y, z).
    """

    def __init__(self, alpha_weight: float, dt: float, n_dof: int = 3):
        super().__init__()
        self.alpha_weight = alpha_weight
        self.dt = dt
        self.n_dof = n_dof

        mat_A, mat_B = build_double_integrator(dt, n_dof)
        self.register_buffer("mat_A", mat_A)   # (2*n_dof, 2*n_dof)
        self.register_buffer("mat_B", mat_B)   # (2*n_dof, n_dof)

    def forward(
        self,
        predictions: dict[str, torch.Tensor],
        targets: dict[str, torch.Tensor],
        state: dict[str, torch.Tensor],
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """
        Compute the inconsistency cost.

        Parameters
        ----------
        predictions : dict
            ``'x_S_next_pred'`` (B, 2*n_dof) and ``'u_S_pred'`` (B, n_dof).
        targets : dict
            ``'x_S_next'`` (B, 2*n_dof) and ``'u_S_opt'`` (B, n_dof).
        state : dict
            ``'x_S_t'`` (B, 2*n_dof).

        Returns
        -------
        total_loss : Tensor
            Scalar loss value.
        components : dict[str, Tensor]
            Individual loss components for logging.
        """
        x_next_pred = predictions["x_S_next_pred"]  # (B, 6)
        u_pred = predictions["u_S_pred"]             # (B, 3)
        x_next = targets["x_S_next"]                 # (B, 6)
        u_opt = targets["u_S_opt"]                   # (B, 3)
        x_t = state["x_S_t"]                         # (B, 6)

        # --- Term 1: state prediction error ----------------------------------
        state_loss = F.mse_loss(x_next_pred, x_next)

        # --- Term 2: control prediction error --------------------------------
        control_loss = F.mse_loss(u_pred, u_opt)

        # --- Term 3: physics-consistency error -------------------------------
        # x_physics = A @ x_t^T + B @ u_pred^T   →  transpose back to (B, 6)
        x_physics = (
            torch.einsum("ij,bj->bi", self.mat_A, x_t)
            + torch.einsum("ij,bj->bi", self.mat_B, u_pred)
        )
        consistency_loss = F.mse_loss(x_physics, x_next_pred)

        # --- Total -----------------------------------------------------------
        total_loss = (
            state_loss
            + control_loss
            + self.alpha_weight * consistency_loss
        )

        components = {
            "state_loss": state_loss.detach(),
            "control_loss": control_loss.detach(),
            "consistency_loss": consistency_loss.detach(),
            "total_loss": total_loss.detach(),
        }
        return total_loss, components


# =============================================================================
# SIMPLE MSE COST
# =============================================================================
class MSECost(nn.Module):
    """
    Simple MSE cost: state prediction error + control prediction error.

    .. math::
        \\mathcal{L} = \\mathrm{MSE}(x^S_{t+1}, \\hat{x}^S_{t+1})
                     + \\mathrm{MSE}(u^S_t, \\hat{u}^S_t)
    """

    def forward(
        self,
        predictions: dict[str, torch.Tensor],
        targets: dict[str, torch.Tensor],
        state: dict[str, torch.Tensor],
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """
        Compute MSE cost.

        Parameters / Returns: same convention as :class:`InconsistencyCost`.
        """
        state_loss = F.mse_loss(
            predictions["x_S_next_pred"], targets["x_S_next"]
        )
        control_loss = F.mse_loss(
            predictions["u_S_pred"], targets["u_S_opt"]
        )
        total_loss = state_loss + control_loss

        components = {
            "state_loss": state_loss.detach(),
            "control_loss": control_loss.detach(),
            "total_loss": total_loss.detach(),
        }
        return total_loss, components


# =============================================================================
# WEIGHTED MSE COST
# =============================================================================
class WeightedMSECost(nn.Module):
    """
    Per-component weighted MSE cost.

    Each element of the state / control vector is multiplied by a
    user-defined weight before computing the loss.  This allows emphasising
    certain DOFs (e.g. surge vs. heave).

    Parameters
    ----------
    state_weights : list[float] or torch.Tensor
        Weights for the 2·n_dof state-prediction components.
    control_weights : list[float] or torch.Tensor
        Weights for the n_dof control-prediction components.
    """

    def __init__(
        self,
        state_weights: list[float] | torch.Tensor | None = None,
        control_weights: list[float] | torch.Tensor | None = None,
    ):
        super().__init__()
        if state_weights is not None:
            if not isinstance(state_weights, torch.Tensor):
                state_weights = torch.tensor(state_weights, dtype=torch.float32)
            self.register_buffer("state_weights", state_weights)
        else:
            self.state_weights = None

        if control_weights is not None:
            if not isinstance(control_weights, torch.Tensor):
                control_weights = torch.tensor(control_weights, dtype=torch.float32)
            self.register_buffer("control_weights", control_weights)
        else:
            self.control_weights = None

    def forward(
        self,
        predictions: dict[str, torch.Tensor],
        targets: dict[str, torch.Tensor],
        state: dict[str, torch.Tensor],
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """
        Compute weighted MSE cost.

        Parameters / Returns: same convention as :class:`InconsistencyCost`.
        """
        state_err = predictions["x_S_next_pred"] - targets["x_S_next"]  # (B, 6)
        control_err = predictions["u_S_pred"] - targets["u_S_opt"]      # (B, 3)

        # Apply per-component weights (broadcast over batch dim)
        if self.state_weights is not None:
            state_err = state_err * self.state_weights.unsqueeze(0)
        if self.control_weights is not None:
            control_err = control_err * self.control_weights.unsqueeze(0)

        state_loss = (state_err ** 2).mean()
        control_loss = (control_err ** 2).mean()
        total_loss = state_loss + control_loss

        components = {
            "state_loss": state_loss.detach(),
            "control_loss": control_loss.detach(),
            "total_loss": total_loss.detach(),
        }
        return total_loss, components


# =============================================================================
# COST FUNCTION FACTORY
# =============================================================================
class CostFunctionFactory:
    """
    Factory that creates cost-function modules from configuration dicts.

    Supported ``config['cost_function']['type']`` values:

    =========== ====================================
    Type        Module
    =========== ====================================
    inconsistency  :class:`InconsistencyCost`
    mse            :class:`MSECost`
    weighted_mse   :class:`WeightedMSECost`
    latex          parsed via :class:`LatexCostParser`
    =========== ====================================

    Examples
    --------
    >>> config = {
    ...     "cost_function": {
    ...         "type": "inconsistency",
    ...         "alpha_weight": 0.5,
    ...     },
    ...     "simulator": {"dt": 0.01},
    ... }
    >>> cost_fn = CostFunctionFactory.create(config)
    """

    @staticmethod
    def create(config: dict) -> nn.Module:
        """
        Instantiate a cost-function module from a configuration dict.

        Parameters
        ----------
        config : dict
            Must contain ``config['cost_function']['type']`` plus any
            type-specific keys (``alpha_weight``, ``dt``, ``latex``, etc.).

        Returns
        -------
        nn.Module
            Ready-to-use loss module.

        Raises
        ------
        ValueError
            If the type is unknown or required parameters are missing.
        """
        cf_cfg = config.get("cost_function", {})
        cost_type = cf_cfg.get("type", "inconsistency")

        if cost_type == "inconsistency":
            alpha = cf_cfg.get("alpha_weight", 1.0)
            dt = config.get("simulator", {}).get("dt", cf_cfg.get("dt", 0.01))
            n_dof = cf_cfg.get("n_dof", 3)
            return InconsistencyCost(alpha_weight=alpha, dt=dt, n_dof=n_dof)

        if cost_type == "mse":
            return MSECost()

        if cost_type == "weighted_mse":
            comp_weights = cf_cfg.get("component_weights", {})
            state_weights = comp_weights.get("state", None)
            control_weights = comp_weights.get("control", None)
            return WeightedMSECost(
                state_weights=state_weights,
                control_weights=control_weights,
            )

        if cost_type == "latex":
            latex_str = cf_cfg.get("latex", "")
            if not latex_str:
                raise ValueError(
                    "cost_function.type='latex' requires a 'latex' key "
                    "containing the LaTeX expression."
                )
            from src.latex_parser import LatexCostParser

            parser = LatexCostParser()
            loss_fn = parser.parse(latex_str)

            # Wrap the raw callable in an nn.Module for uniform interface
            return _LatexCostModule(loss_fn, cf_cfg)

        raise ValueError(
            f"Unknown cost function type '{cost_type}'.  "
            f"Supported: inconsistency, mse, weighted_mse, latex."
        )


# =============================================================================
# INTERNAL: nn.Module wrapper for LaTeX-parsed callables
# =============================================================================
class _LatexCostModule(nn.Module):
    """Thin ``nn.Module`` wrapper around a LaTeX-parsed loss callable."""

    def __init__(self, loss_fn, cfg: dict):
        super().__init__()
        self._loss_fn = loss_fn
        self._params = {
            "alpha_weight": cfg.get("alpha_weight", 1.0),
            "dt": cfg.get("dt", 0.01),
            "n_dof": cfg.get("n_dof", 3),
            "threshold": cfg.get("threshold", 0.17),
        }

    def forward(
        self,
        predictions: dict[str, torch.Tensor],
        targets: dict[str, torch.Tensor],
        state: dict[str, torch.Tensor],
    ) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """Delegate to the wrapped loss callable."""
        total = self._loss_fn(predictions, targets, state, self._params)
        return total, {"total_loss": total.detach()}
