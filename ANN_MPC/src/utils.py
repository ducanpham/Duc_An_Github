"""
Shared Utilities for ANN-MPC Motion Cueing Algorithm
=====================================================
Contains:
    - LaTeX symbol ↔ code variable mapping table
    - Double integrator state-space matrices (A, B)
    - Configuration loading
    - Reproducibility helpers
"""

import os
import random
import yaml
import numpy as np
import torch


# =============================================================================
# LATEX SYMBOL TABLE (Section 5 of specification)
# =============================================================================
# Maps LaTeX notation → code variable names → descriptions
LATEX_SYMBOL_TABLE = {
    r"x_t^D": {
        "code_var": "x_D_t",
        "description": "Trạng thái xe ảo (Specific forces & Angular velocities) tại t",
        "dims": 6,
        "components": ["x_D_ax", "x_D_ay", "x_D_az", "x_D_wx", "x_D_wy", "x_D_wz"],
    },
    r"x_t^S": {
        "code_var": "x_S_t",
        "description": "Trạng thái hiện tại bệ mô phỏng (Position & Velocity) tại t",
        "dims": 6,
        "components": ["x_S_px", "x_S_py", "x_S_pz", "x_S_vx", "x_S_vy", "x_S_vz"],
    },
    r"u_t^S": {
        "code_var": "u_S_opt",
        "description": "Lệnh gia tốc tối ưu từ dataset (Label)",
        "dims": 3,
        "components": ["u_S_opt_ax", "u_S_opt_ay", "u_S_opt_az"],
    },
    r"\hat{u}_t^S": {
        "code_var": "u_S_pred",
        "description": "Lệnh gia tốc do mạng ANN dự đoán",
        "dims": 3,
    },
    r"\hat{x}_{t+1}^S": {
        "code_var": "x_S_next_pred",
        "description": "Trạng thái bệ tiếp theo do mạng ANN dự đoán",
        "dims": 6,
    },
    r"sF_{veh}": {
        "code_var": "sf_veh",
        "description": "Lực đặc trưng (Specific force) của xe mô phỏng",
    },
    r"sF_{sim}": {
        "code_var": "sf_sim",
        "description": "Lực đặc trưng (Specific force) tạo ra bởi bệ mô phỏng",
    },
    r"\alpha": {
        "code_var": "alpha_weight",
        "description": "Trọng số phạt cho lỗi không nhất quán (Inconsistency weight)",
    },
    r"A": {
        "code_var": "mat_A",
        "description": "Ma trận không gian trạng thái A (Double Integrator)",
    },
    r"B": {
        "code_var": "mat_B",
        "description": "Ma trận không gian trạng thái B (Double Integrator)",
    },
}

# Reverse mapping: code variable name → LaTeX symbol
CODE_TO_LATEX = {v["code_var"]: k for k, v in LATEX_SYMBOL_TABLE.items()}

# CSV column groups for data pipeline
CSV_COLUMNS = {
    "timestamp": ["timestamp"],
    "x_D_t": ["x_D_ax", "x_D_ay", "x_D_az", "x_D_wx", "x_D_wy", "x_D_wz"],
    "x_S_t": ["x_S_px", "x_S_py", "x_S_pz", "x_S_vx", "x_S_vy", "x_S_vz"],
    "u_S_opt": ["u_S_opt_ax", "u_S_opt_ay", "u_S_opt_az"],
}

# Perception thresholds (Reid & Nahon)
PERCEPTION_THRESHOLDS = {
    "surge": 0.17,    # m/s² (longitudinal)
    "sway": 0.17,     # m/s² (lateral)
    "heave": 0.28,    # m/s² (vertical)
    "tilt_rate": 3.0, # °/s
}


# =============================================================================
# DOUBLE INTEGRATOR STATE-SPACE MODEL
# =============================================================================
def build_double_integrator(dt: float, n_dof: int = 3) -> tuple:
    """
    Build discrete-time double integrator matrices (ZOH discretization).

    Single DOF:
        A_1 = [[1, dt],     B_1 = [[0.5*dt²],
               [0,  1]]            [dt     ]]

    Full system: block-diagonal expansion for n_dof independent channels.

    Parameters
    ----------
    dt : float
        Sampling period in seconds.
    n_dof : int
        Number of degrees of freedom (default: 3 for x, y, z translation).

    Returns
    -------
    mat_A : torch.Tensor
        State transition matrix, shape (2*n_dof, 2*n_dof).
    mat_B : torch.Tensor
        Input matrix, shape (2*n_dof, n_dof).
    """
    # Single DOF matrices
    A_1 = np.array([[1.0, dt],
                    [0.0, 1.0]])
    B_1 = np.array([[0.5 * dt ** 2],
                    [dt]])

    # Block-diagonal expansion
    A_full = np.zeros((2 * n_dof, 2 * n_dof))
    B_full = np.zeros((2 * n_dof, n_dof))

    for i in range(n_dof):
        row_start = 2 * i
        A_full[row_start:row_start + 2, row_start:row_start + 2] = A_1
        B_full[row_start:row_start + 2, i:i + 1] = B_1

    mat_A = torch.tensor(A_full, dtype=torch.float32)
    mat_B = torch.tensor(B_full, dtype=torch.float32)

    return mat_A, mat_B


# =============================================================================
# CONFIGURATION LOADING
# =============================================================================
def load_config(config_path: str) -> dict:
    """
    Load YAML configuration file.

    Parameters
    ----------
    config_path : str
        Path to the YAML configuration file.

    Returns
    -------
    config : dict
        Configuration dictionary.
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config


def get_default_config() -> dict:
    """Load the default configuration from config/default_config.yaml."""
    default_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "config",
        "default_config.yaml",
    )
    return load_config(default_path)


# =============================================================================
# REPRODUCIBILITY
# =============================================================================
def set_seed(seed: int = 42):
    """
    Set random seeds for reproducibility across Python, NumPy, and PyTorch.

    Parameters
    ----------
    seed : int
        Random seed value.
    """
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


# =============================================================================
# DEVICE SELECTION
# =============================================================================
def get_device() -> torch.device:
    """Auto-detect best available device (CUDA > CPU)."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def print_symbol_table():
    """Print the LaTeX ↔ Code symbol mapping table."""
    print("\n" + "=" * 80)
    print("LATEX SYMBOL TABLE — ANN-MPC Motion Cueing Algorithm")
    print("=" * 80)
    print(f"{'LaTeX Symbol':<25} {'Code Variable':<20} {'Description'}")
    print("-" * 80)
    for latex_sym, info in LATEX_SYMBOL_TABLE.items():
        print(f"{latex_sym:<25} {info['code_var']:<20} {info['description']}")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    print_symbol_table()

    # Demo: build double integrator
    dt = 0.01
    A, B = build_double_integrator(dt, n_dof=3)
    print(f"Double Integrator (dt={dt}, 3-DOF):")
    print(f"  A shape: {A.shape}")
    print(f"  B shape: {B.shape}")
    print(f"  A =\n{A}")
    print(f"  B =\n{B}")
