"""
Generate Synthetic Training Data for ANN-MPC
=============================================
Creates a realistic CSV dataset using a double-integrator platform model
driven by sinusoidal + noise driving signals. Simulates a simplified
MPC-optimal control solution for labeling.

Usage:
    python scripts/generate_sample_data.py [--output PATH] [--num_samples N] [--dt DT]
"""

import argparse
import os
import sys
import numpy as np
import pandas as pd

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.utils import CSV_COLUMNS, build_double_integrator


def generate_driving_signals(num_samples: int, dt: float, seed: int = 42) -> dict:
    """
    Generate synthetic vehicle driving signals (specific forces + angular velocities).

    Simulates a driving scenario with:
    - Lane change maneuvers (lateral sF)
    - Braking/acceleration events (longitudinal sF)
    - Road bumps (vertical sF)
    - Steering oscillations (angular velocities)

    Parameters
    ----------
    num_samples : int
        Number of time steps to generate.
    dt : float
        Sampling period in seconds.
    seed : int
        Random seed for reproducibility.

    Returns
    -------
    signals : dict
        Dictionary with keys matching CSV column names for x_D_t.
    """
    rng = np.random.default_rng(seed)
    t = np.arange(num_samples) * dt

    # --- Specific forces (m/s²) ---
    # Longitudinal: braking/accel events (low freq + impulses)
    x_D_ax = (
        0.8 * np.sin(2 * np.pi * 0.15 * t)
        + 0.3 * np.sin(2 * np.pi * 0.5 * t)
        + 0.1 * rng.standard_normal(num_samples)
    )
    # Add braking event
    brake_start = int(0.3 * num_samples)
    brake_end = int(0.35 * num_samples)
    x_D_ax[brake_start:brake_end] -= 2.5

    # Lateral: lane change maneuvers
    x_D_ay = (
        1.2 * np.sin(2 * np.pi * 0.08 * t)
        + 0.5 * np.sin(2 * np.pi * 0.3 * t + np.pi / 4)
        + 0.08 * rng.standard_normal(num_samples)
    )

    # Vertical: road surface
    x_D_az = (
        0.3 * np.sin(2 * np.pi * 1.5 * t)
        + 0.15 * np.sin(2 * np.pi * 3.0 * t)
        + 9.81  # gravity offset
        + 0.05 * rng.standard_normal(num_samples)
    )

    # --- Angular velocities (rad/s) ---
    x_D_wx = 0.1 * np.sin(2 * np.pi * 0.2 * t) + 0.02 * rng.standard_normal(num_samples)
    x_D_wy = 0.15 * np.sin(2 * np.pi * 0.1 * t) + 0.02 * rng.standard_normal(num_samples)
    x_D_wz = 0.3 * np.sin(2 * np.pi * 0.08 * t) + 0.03 * rng.standard_normal(num_samples)

    return {
        "x_D_ax": x_D_ax,
        "x_D_ay": x_D_ay,
        "x_D_az": x_D_az,
        "x_D_wx": x_D_wx,
        "x_D_wy": x_D_wy,
        "x_D_wz": x_D_wz,
    }


def simulate_platform_response(
    driving_signals: dict,
    num_samples: int,
    dt: float,
    seed: int = 42,
) -> dict:
    """
    Simulate platform response using a double-integrator model
    with a simplified MPC-like optimal controller.

    The controller minimizes tracking error while respecting workspace limits,
    using a simple proportional-derivative (PD) approach as MPC surrogate.

    Parameters
    ----------
    driving_signals : dict
        Vehicle driving signals (specific forces).
    num_samples : int
        Number of time steps.
    dt : float
        Sampling period.
    seed : int
        Random seed.

    Returns
    -------
    platform_data : dict
        Dictionary with platform states (x_S_t) and optimal controls (u_S_opt).
    """
    rng = np.random.default_rng(seed + 1)

    # Platform workspace limits (meters)
    pos_limit = 0.5  # ±0.5m stroke
    vel_limit = 1.0  # ±1.0 m/s

    # PD controller gains (tuned for stable tracking)
    Kp = 4.0   # Position gain (return-to-center)
    Kd = 3.0   # Velocity damping
    Kf = 0.6   # Feedforward gain (track driver signal)

    # Initialize platform states (3 DOF: x, y, z)
    positions = np.zeros((num_samples, 3))
    velocities = np.zeros((num_samples, 3))
    accelerations = np.zeros((num_samples, 3))

    # Driver specific forces as array
    sf_driver = np.column_stack([
        driving_signals["x_D_ax"],
        driving_signals["x_D_ay"],
        driving_signals["x_D_az"] - 9.81,  # Remove gravity offset for control
    ])

    # Simple high-pass filter effect: only track transient components
    # This mimics the washout behavior of a real MCA
    alpha_hp = 0.98  # High-pass filter coefficient
    sf_filtered = np.zeros_like(sf_driver)
    sf_prev = np.zeros(3)
    for i in range(num_samples):
        sf_filtered[i] = alpha_hp * (sf_filtered[max(0, i - 1)] + sf_driver[i] - sf_prev)
        sf_prev = sf_driver[i].copy()

    # Simulate platform dynamics with PD controller
    for i in range(1, num_samples):
        # Optimal control: feedforward + PD feedback
        u_optimal = (
            Kf * sf_filtered[i]             # Feedforward: track filtered driver signal
            - Kp * positions[i - 1]          # Return to center (washout)
            - Kd * velocities[i - 1]         # Damping
        )

        # Soft saturation (tanh limiting for smooth control)
        acc_limit = 5.0  # m/s²
        u_optimal = acc_limit * np.tanh(u_optimal / acc_limit)

        # Double integrator dynamics
        positions[i] = positions[i - 1] + velocities[i - 1] * dt + 0.5 * u_optimal * dt ** 2
        velocities[i] = velocities[i - 1] + u_optimal * dt

        # Enforce workspace limits with elastic bounce
        for axis in range(3):
            if abs(positions[i, axis]) > pos_limit:
                positions[i, axis] = np.sign(positions[i, axis]) * pos_limit
                velocities[i, axis] *= -0.3  # Damped bounce

            if abs(velocities[i, axis]) > vel_limit:
                velocities[i, axis] = np.sign(velocities[i, axis]) * vel_limit

        accelerations[i] = u_optimal

    return {
        "x_S_px": positions[:, 0],
        "x_S_py": positions[:, 1],
        "x_S_pz": positions[:, 2],
        "x_S_vx": velocities[:, 0],
        "x_S_vy": velocities[:, 1],
        "x_S_vz": velocities[:, 2],
        "u_S_opt_ax": accelerations[:, 0],
        "u_S_opt_ay": accelerations[:, 1],
        "u_S_opt_az": accelerations[:, 2],
    }


def generate_sample_csv(
    output_path: str,
    num_samples: int = 5000,
    dt: float = 0.01,
    seed: int = 42,
) -> str:
    """
    Generate a complete sample CSV file for ANN-MPC training.

    Parameters
    ----------
    output_path : str
        Path to save the CSV file.
    num_samples : int
        Number of time steps to generate.
    dt : float
        Sampling period in seconds.
    seed : int
        Random seed for reproducibility.

    Returns
    -------
    output_path : str
        Path to the saved CSV file.
    """
    print(f"Generating {num_samples} samples with dt={dt}s (total: {num_samples*dt:.1f}s)...")

    # Generate driving signals
    driving = generate_driving_signals(num_samples, dt, seed)

    # Simulate platform response
    platform = simulate_platform_response(driving, num_samples, dt, seed)

    # Build DataFrame
    timestamps = np.arange(num_samples) * dt
    data = {"timestamp": timestamps}
    data.update(driving)
    data.update(platform)

    df = pd.DataFrame(data)

    # Verify all expected columns are present
    all_expected_cols = (
        CSV_COLUMNS["timestamp"]
        + CSV_COLUMNS["x_D_t"]
        + CSV_COLUMNS["x_S_t"]
        + CSV_COLUMNS["u_S_opt"]
    )
    assert list(df.columns) == all_expected_cols, (
        f"Column mismatch!\nExpected: {all_expected_cols}\nGot: {list(df.columns)}"
    )

    # Save
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"✓ Saved {len(df)} rows to {output_path}")
    print(f"  Columns: {list(df.columns)}")
    print(f"  Time range: {df['timestamp'].iloc[0]:.3f}s – {df['timestamp'].iloc[-1]:.3f}s")

    # Print basic statistics
    print("\n  Signal statistics:")
    for col in CSV_COLUMNS["x_D_t"][:3]:
        print(f"    {col}: mean={df[col].mean():.3f}, std={df[col].std():.3f}, "
              f"range=[{df[col].min():.3f}, {df[col].max():.3f}]")
    for col in CSV_COLUMNS["u_S_opt"]:
        print(f"    {col}: mean={df[col].mean():.3f}, std={df[col].std():.3f}, "
              f"range=[{df[col].min():.3f}, {df[col].max():.3f}]")

    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic training data for ANN-MPC Motion Cueing"
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default="data/sample_training.csv",
        help="Output CSV file path (default: data/sample_training.csv)",
    )
    parser.add_argument(
        "--num_samples", "-n",
        type=int,
        default=5000,
        help="Number of time steps to generate (default: 5000)",
    )
    parser.add_argument(
        "--dt",
        type=float,
        default=0.01,
        help="Sampling period in seconds (default: 0.01)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed (default: 42)",
    )
    args = parser.parse_args()

    generate_sample_csv(args.output, args.num_samples, args.dt, args.seed)


if __name__ == "__main__":
    main()
