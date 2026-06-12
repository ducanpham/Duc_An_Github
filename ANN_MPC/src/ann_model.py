"""
ANN-MPC Neural Network Model
==============================
Multi-Layer Perceptron (MLP) for predicting simulator platform state
and optimal control commands from vehicle state and current platform state.

Architecture
------------
    Input:  [x_D_t, x_S_t]  →  concatenated driving + simulator state
    Hidden: configurable depth, width, activation, dropout
    Output: [x_S_next_pred, u_S_pred]  →  predicted next state + control

Notation follows the LaTeX symbol table defined in ``src/utils.py``.
"""

from __future__ import annotations

from typing import Dict

import torch
import torch.nn as nn


# =============================================================================
# ACTIVATION FACTORY
# =============================================================================
def get_activation(name: str) -> nn.Module:
    """
    Map a human-readable activation name to a PyTorch activation module.

    Parameters
    ----------
    name : str
        One of ``'tanh'``, ``'relu'``, ``'leaky_relu'``, ``'elu'``,
        ``'sigmoid'``.  Matching is case-insensitive.

    Returns
    -------
    nn.Module
        Corresponding PyTorch activation layer (un-initialised instance).

    Raises
    ------
    ValueError
        If *name* is not in the supported set.
    """
    activations = {
        "tanh": nn.Tanh,
        "relu": nn.ReLU,
        "leaky_relu": nn.LeakyReLU,
        "elu": nn.ELU,
        "sigmoid": nn.Sigmoid,
    }
    key = name.strip().lower()
    if key not in activations:
        raise ValueError(
            f"Unsupported activation '{name}'. "
            f"Choose from: {list(activations.keys())}"
        )
    return activations[key]()


# =============================================================================
# MLP MODEL
# =============================================================================
class ANNMPCModel(nn.Module):
    """
    Multi-Layer Perceptron for ANN-MPC motion cueing.

    The network receives the concatenation of the driving-state vector
    :math:`x_t^D` (6-D) and the current simulator-state vector
    :math:`x_t^S` (6-D), and predicts:

    * :math:`\\hat{x}_{t+1}^S` — next simulator state (6-D per horizon step)
    * :math:`\\hat{u}_t^S`     — optimal control command (3-D per horizon step)

    Parameters
    ----------
    config : dict
        Full project configuration dictionary.  The ``'model'`` sub-dict
        must contain (all have sensible defaults in ``default_config.yaml``):

        - ``input_dim_xD``       : int   (default 6)
        - ``input_dim_xS``       : int   (default 6)
        - ``output_dim_xS_next`` : int   (default 6)
        - ``output_dim_uS``      : int   (default 3)
        - ``hidden_size``        : int   (default 128)
        - ``num_hidden_layers``  : int   (default 3)
        - ``activation``         : str   (default ``'tanh'``)
        - ``dropout``            : float (default 0.0)
        - ``prediction_horizon`` : int   (default 1)
    """

    def __init__(self, config: dict) -> None:
        super().__init__()

        mcfg = config["model"]

        # --- Dimension bookkeeping ----------------------------------------
        self.input_dim_xD: int = mcfg.get("input_dim_xD", 6)
        self.input_dim_xS: int = mcfg.get("input_dim_xS", 6)
        self.output_dim_xS_next: int = mcfg.get("output_dim_xS_next", 6)
        self.output_dim_uS: int = mcfg.get("output_dim_uS", 3)
        self.prediction_horizon: int = mcfg.get("prediction_horizon", 1)

        input_dim: int = self.input_dim_xD + self.input_dim_xS
        output_dim: int = (
            (self.output_dim_xS_next + self.output_dim_uS)
            * self.prediction_horizon
        )

        hidden_size: int = mcfg.get("hidden_size", 128)
        num_hidden_layers: int = mcfg.get("num_hidden_layers", 3)
        activation_name: str = mcfg.get("activation", "tanh")
        dropout: float = mcfg.get("dropout", 0.0)

        # --- Store for summary / export -----------------------------------
        self.hidden_size = hidden_size
        self.num_hidden_layers = num_hidden_layers
        self.activation_name = activation_name
        self.dropout_rate = dropout
        self._input_dim = input_dim
        self._output_dim = output_dim

        # --- Build sequential network ------------------------------------
        layers: list[nn.Module] = []

        # Input layer
        layers.append(nn.Linear(input_dim, hidden_size))
        layers.append(get_activation(activation_name))

        # Hidden layers  (num_hidden_layers - 1 additional hidden blocks)
        for _ in range(num_hidden_layers - 1):
            layers.append(nn.Linear(hidden_size, hidden_size))
            layers.append(get_activation(activation_name))
            if dropout > 0.0:
                layers.append(nn.Dropout(p=dropout))

        # Output layer (linear activation — no nonlinearity)
        layers.append(nn.Linear(hidden_size, output_dim))

        self.network = nn.Sequential(*layers)

        # --- Weight initialisation ----------------------------------------
        self._init_weights()

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------
    def _init_weights(self) -> None:
        """Apply Xavier uniform initialisation to all Linear weight matrices."""
        for module in self.network.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                if module.bias is not None:
                    nn.init.zeros_(module.bias)

    # ------------------------------------------------------------------
    # Forward pass
    # ------------------------------------------------------------------
    def forward(
        self,
        x_D_t: torch.Tensor,
        x_S_t: torch.Tensor,
    ) -> Dict[str, torch.Tensor]:
        """
        Forward pass through the MLP.

        Parameters
        ----------
        x_D_t : torch.Tensor
            Driving (vehicle) state, shape ``(batch, input_dim_xD)``.
        x_S_t : torch.Tensor
            Current simulator state, shape ``(batch, input_dim_xS)``.

        Returns
        -------
        dict[str, torch.Tensor]
            ``'x_S_next_pred'`` — predicted next simulator state.
                Shape ``(batch, output_dim_xS_next)`` if horizon == 1,
                else ``(batch, horizon, output_dim_xS_next)``.
            ``'u_S_pred'`` — predicted optimal control.
                Shape ``(batch, output_dim_uS)`` if horizon == 1,
                else ``(batch, horizon, output_dim_uS)``.
        """
        # Concatenate along feature dimension
        x = torch.cat([x_D_t, x_S_t], dim=-1)  # (batch, input_dim)
        out = self.network(x)                    # (batch, output_dim)

        H = self.prediction_horizon
        dim_state = self.output_dim_xS_next
        dim_ctrl = self.output_dim_uS
        per_step = dim_state + dim_ctrl  # 9 per horizon step

        if H == 1:
            # Single-step: keep 2-D tensors
            x_S_next_pred = out[:, :dim_state]             # (batch, 6)
            u_S_pred = out[:, dim_state:per_step]           # (batch, 3)
        else:
            # Multi-step: reshape → (batch, H, per_step) then split
            out = out.view(-1, H, per_step)
            x_S_next_pred = out[:, :, :dim_state]           # (batch, H, 6)
            u_S_pred = out[:, :, dim_state:per_step]         # (batch, H, 3)

        return {
            "x_S_next_pred": x_S_next_pred,
            "u_S_pred": u_S_pred,
        }

    # ------------------------------------------------------------------
    # ONNX export
    # ------------------------------------------------------------------
    def export_onnx(
        self,
        save_path: str,
        device: str = "cpu",
    ) -> None:
        """
        Export the model to ONNX format with dynamic batch size.

        Parameters
        ----------
        save_path : str
            Destination file path (e.g. ``'exports/ann_mpc.onnx'``).
        device : str
            Device to place dummy inputs on (default ``'cpu'``).
        """
        import os

        self.eval()
        dev = torch.device(device)
        self.to(dev)

        dummy_xD = torch.randn(1, self.input_dim_xD, device=dev)
        dummy_xS = torch.randn(1, self.input_dim_xS, device=dev)

        # Ensure parent directory exists
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)

        torch.onnx.export(
            self,
            (dummy_xD, dummy_xS),
            save_path,
            input_names=["x_D_t", "x_S_t"],
            output_names=["x_S_next_pred", "u_S_pred"],
            dynamic_axes={
                "x_D_t": {0: "batch_size"},
                "x_S_t": {0: "batch_size"},
                "x_S_next_pred": {0: "batch_size"},
                "u_S_pred": {0: "batch_size"},
            },
            opset_version=17,
        )
        print(f"[ANNMPCModel] ONNX model exported → {save_path}")


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================
def count_parameters(model: nn.Module) -> int:
    """
    Count the total number of trainable parameters in a model.

    Parameters
    ----------
    model : nn.Module
        Any PyTorch module.

    Returns
    -------
    int
        Total number of parameters with ``requires_grad=True``.
    """
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def model_summary(model: ANNMPCModel, config: dict) -> str:
    """
    Return a human-readable summary of the ANN-MPC model architecture.

    Parameters
    ----------
    model : ANNMPCModel
        An instantiated model.
    config : dict
        The project configuration dictionary used to build *model*.

    Returns
    -------
    str
        Multi-line formatted summary string.
    """
    n_params = count_parameters(model)
    mcfg = config["model"]

    lines = [
        "=" * 60,
        "ANN-MPC Model Summary",
        "=" * 60,
        f"  Input dim (x_D_t) : {model.input_dim_xD}",
        f"  Input dim (x_S_t) : {model.input_dim_xS}",
        f"  Total input dim   : {model._input_dim}",
        f"  Output dim (x_S)  : {model.output_dim_xS_next}",
        f"  Output dim (u_S)  : {model.output_dim_uS}",
        f"  Total output dim  : {model._output_dim}",
        "-" * 60,
        f"  Hidden size       : {model.hidden_size}",
        f"  Num hidden layers : {model.num_hidden_layers}",
        f"  Activation        : {model.activation_name}",
        f"  Dropout           : {model.dropout_rate}",
        f"  Prediction horizon: {model.prediction_horizon}",
        "-" * 60,
        f"  Trainable params  : {n_params:,}",
        "=" * 60,
    ]
    return "\n".join(lines)
