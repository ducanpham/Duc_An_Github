"""
ANN-MPC Evaluation Script
==========================
Evaluates a trained ANN-MPC model and generates comparison plots.

Usage:
    python scripts/evaluate.py --config config/default_config.yaml
    python scripts/evaluate.py --checkpoint checkpoints/best_model.pt
    python scripts/evaluate.py --checkpoint checkpoints/best_model.pt --baselines baselines.csv
"""

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import torch

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.utils import load_config, set_seed, get_device
from src.data_pipeline import DataPipeline
from src.ann_model import ANNMPCModel
from src.evaluation import MetricsCalculator
from src.visualization import (
    plot_time_series_comparison,
    plot_metrics_bar_chart,
    plot_training_loss,
    plot_prediction_scatter,
    plot_full_report,
)


def load_trained_model(checkpoint_path: str, device: torch.device):
    """
    Load a trained model from checkpoint.

    Parameters
    ----------
    checkpoint_path : str
        Path to the .pt checkpoint file.
    device : torch.device
        Device to load model on.

    Returns
    -------
    model : ANNMPCModel
        Loaded model in eval mode.
    config : dict
        Config used during training.
    norm_params : dict or None
        Normalization parameters.
    """
    checkpoint = torch.load(checkpoint_path, map_location=device, weights_only=False)
    config = checkpoint["config"]
    norm_params = checkpoint.get("normalization_params", None)

    model = ANNMPCModel(config).to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    print(f"  Loaded model from epoch {checkpoint['epoch']}")
    print(f"  Val loss at checkpoint: {checkpoint['val_loss']:.6f}")

    return model, config, norm_params


@torch.no_grad()
def predict_on_dataset(
    model: torch.nn.Module,
    dataloader: torch.utils.data.DataLoader,
    device: torch.device,
) -> dict:
    """
    Run predictions on an entire dataset.

    Returns
    -------
    results : dict
        Dictionary with arrays: x_S_next_pred, u_S_pred, x_S_next_actual,
        u_S_opt_actual, x_D_t, x_S_t
    """
    model.eval()
    all_x_S_next_pred = []
    all_u_S_pred = []
    all_x_S_next_actual = []
    all_u_S_opt_actual = []
    all_x_D_t = []
    all_x_S_t = []

    for batch in dataloader:
        x_D_t = batch["x_D_t"].to(device)
        x_S_t = batch["x_S_t"].to(device)

        predictions = model(x_D_t, x_S_t)

        all_x_S_next_pred.append(predictions["x_S_next_pred"].cpu().numpy())
        all_u_S_pred.append(predictions["u_S_pred"].cpu().numpy())
        all_x_S_next_actual.append(batch["x_S_next"].numpy())
        all_u_S_opt_actual.append(batch["u_S_opt"].numpy())
        all_x_D_t.append(batch["x_D_t"].numpy())
        all_x_S_t.append(batch["x_S_t"].numpy())

    return {
        "x_S_next_pred": np.concatenate(all_x_S_next_pred, axis=0),
        "u_S_pred": np.concatenate(all_u_S_pred, axis=0),
        "x_S_next_actual": np.concatenate(all_x_S_next_actual, axis=0),
        "u_S_opt_actual": np.concatenate(all_u_S_opt_actual, axis=0),
        "x_D_t": np.concatenate(all_x_D_t, axis=0),
        "x_S_t": np.concatenate(all_x_S_t, axis=0),
    }


def compute_specific_forces(results: dict, dt: float = 0.01) -> dict:
    """
    Compute specific forces from predictions and actuals.

    For comparison purposes:
    - sf_veh: vehicle specific forces from x_D_t (driver accelerations)
    - sf_sim_ann: specific forces from ANN-MPC predicted accelerations
    - sf_sim_actual: specific forces from optimal control (labels)

    Parameters
    ----------
    results : dict
        Prediction results from predict_on_dataset.
    dt : float
        Sampling period.

    Returns
    -------
    forces : dict
        Specific forces for each algorithm.
    """
    # Vehicle reference: driver specific forces (first 3 components of x_D_t)
    sf_veh = results["x_D_t"][:, :3]  # (ax, ay, az)

    # ANN-MPC: predicted control accelerations
    sf_sim_ann = results["u_S_pred"][:, :3]

    # MPC/OC reference: optimal control from dataset
    sf_sim_opt = results["u_S_opt_actual"][:, :3]

    # Simplified CW-MCA: high-pass filtered vehicle forces (basic washout)
    alpha_hp = 0.95
    sf_sim_cw = np.zeros_like(sf_veh)
    for i in range(1, len(sf_veh)):
        sf_sim_cw[i] = alpha_hp * (sf_sim_cw[i - 1] + sf_veh[i] - sf_veh[i - 1])

    return {
        "sf_veh": sf_veh,
        "ANN-MPC": sf_sim_ann,
        "MPC/OC-MCA": sf_sim_opt,
        "CW-MCA": sf_sim_cw,
    }


def evaluate(config: dict, checkpoint_path: str = None, baselines_csv: str = None):
    """
    Full evaluation pipeline.

    Parameters
    ----------
    config : dict
        Configuration dictionary.
    checkpoint_path : str, optional
        Path to model checkpoint. If None, uses default.
    baselines_csv : str, optional
        Path to CSV with precomputed baseline results.
    """
    device = get_device()
    set_seed(config["training"].get("seed", 42))
    output_dir = config.get("plotting", {}).get("output_dir", "results/plots")
    os.makedirs(output_dir, exist_ok=True)

    print(f"\n{'='*70}")
    print(f"  ANN-MPC Motion Cueing — Evaluation")
    print(f"{'='*70}")
    print(f"  Device: {device}")

    # ---- Load Model ----
    print(f"\n[1/5] Loading model...")
    if checkpoint_path is None:
        checkpoint_path = os.path.join(
            config["training"].get("checkpoint_dir", "checkpoints"),
            "best_model.pt",
        )
    model, train_config, norm_params = load_trained_model(checkpoint_path, device)

    # ---- Load Data ----
    print(f"\n[2/5] Loading test data...")
    pipeline = DataPipeline(config)
    csv_path = config["data"].get("csv_path", "data/sample_training.csv")
    _, _, test_loader = pipeline.prepare(csv_path)
    print(f"  Test batches: {len(test_loader)}")

    # ---- Predictions ----
    print(f"\n[3/5] Running predictions...")
    results = predict_on_dataset(model, test_loader, device)
    print(f"  Predicted samples: {len(results['x_S_next_pred'])}")

    # ---- Compute Specific Forces ----
    dt = config["training"].get("dt", 0.01)
    forces = compute_specific_forces(results, dt)

    # Load baselines if provided
    if baselines_csv and os.path.exists(baselines_csv):
        print(f"  Loading baselines from {baselines_csv}...")
        bl_df = pd.read_csv(baselines_csv)
        if "cw_mca_ax" in bl_df.columns:
            forces["CW-MCA"] = bl_df[["cw_mca_ax", "cw_mca_ay", "cw_mca_az"]].values
        if "mpc_oc_ax" in bl_df.columns:
            forces["MPC/OC-MCA"] = bl_df[["mpc_oc_ax", "mpc_oc_ay", "mpc_oc_az"]].values

    # ---- Compute Metrics ----
    print(f"\n[4/5] Computing metrics...")
    metrics_calc = MetricsCalculator(config)

    # Prepare algorithm results for comparison
    algorithm_sf = {
        k: v for k, v in forces.items() if k != "sf_veh"
    }

    # Compute metrics for each algorithm and axis
    axis_names = ["x", "y", "z"]
    all_metrics = []
    for algo_name, sf_sim in algorithm_sf.items():
        for axis_idx, axis_name in enumerate(axis_names):
            sf_veh_axis = forces["sf_veh"][:, axis_idx]
            sf_sim_axis = sf_sim[:, axis_idx]

            # Ensure same length
            min_len = min(len(sf_veh_axis), len(sf_sim_axis))
            metrics = metrics_calc.compute_all(
                sf_veh_axis[:min_len],
                sf_sim_axis[:min_len],
                axis_name=axis_name,
                dt=dt,
            )
            metrics["Algorithm"] = algo_name
            all_metrics.append(metrics)

    metrics_df = pd.DataFrame(all_metrics)
    print(f"\n  Metrics Summary:")
    print(metrics_df.to_string(index=False))

    # Save metrics to CSV
    metrics_path = os.path.join(output_dir, "metrics_comparison.csv")
    metrics_df.to_csv(metrics_path, index=False)
    print(f"\n  Metrics saved: {metrics_path}")

    # ---- Generate Plots ----
    print(f"\n[5/5] Generating plots...")
    time_axis = np.arange(len(forces["sf_veh"])) * dt

    # Prepare algorithm results as dict of (N,3) arrays for plotting
    algo_results_3d = {
        k: v for k, v in forces.items() if k != "sf_veh"
    }

    thresholds = config.get("evaluation", {}).get("perception_threshold", {})
    threshold_values = {
        "x": thresholds.get("x", 0.17),
        "y": thresholds.get("y", 0.17),
        "z": thresholds.get("z", 0.28),
    }

    # 1. Time-series comparison
    fig1, _ = plot_time_series_comparison(
        time=time_axis,
        sf_veh=forces["sf_veh"],
        algorithm_results=algo_results_3d,
        thresholds=threshold_values,
        save_path=os.path.join(output_dir, "time_series_comparison.png"),
    )
    print(f"  ✓ Time-series plot saved")

    # 2. Metrics bar chart (RMSE)
    fig2, _ = plot_metrics_bar_chart(
        metrics_df=metrics_df,
        metric_name="RMSE",
        save_path=os.path.join(output_dir, "rmse_bar_chart.png"),
    )
    print(f"  ✓ RMSE bar chart saved")

    # 3. Metrics bar chart (False Cue Error)
    fig3, _ = plot_metrics_bar_chart(
        metrics_df=metrics_df,
        metric_name="FalseCueError",
        save_path=os.path.join(output_dir, "false_cue_bar_chart.png"),
    )
    print(f"  ✓ False Cue Error bar chart saved")

    # 4. Training loss curve (if history exists)
    history_path = os.path.join(
        config["training"].get("checkpoint_dir", "checkpoints"),
        "training_history.json",
    )
    if os.path.exists(history_path):
        with open(history_path, "r") as f:
            history = json.load(f)
        train_losses = [h["total_loss"] for h in history["train"]]
        val_losses = [h["total_loss"] for h in history["val"]]
        fig4, _ = plot_training_loss(
            train_losses=train_losses,
            val_losses=val_losses,
            save_path=os.path.join(output_dir, "training_loss.png"),
        )
        print(f"  ✓ Training loss curve saved")

    # 5. Prediction scatter plot
    fig5, _ = plot_prediction_scatter(
        actual=np.concatenate([results["x_S_next_actual"], results["u_S_opt_actual"]], axis=1),
        predicted=np.concatenate([results["x_S_next_pred"], results["u_S_pred"]], axis=1),
        save_path=os.path.join(output_dir, "prediction_scatter.png"),
    )
    print(f"  ✓ Prediction scatter plot saved")

    print(f"\n{'='*70}")
    print(f"  Evaluation complete!")
    print(f"  All plots saved to: {output_dir}/")
    print(f"{'='*70}\n")

    return metrics_df, forces


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate ANN-MPC Motion Cueing Algorithm"
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="config/default_config.yaml",
        help="Path to YAML config file",
    )
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="Path to model checkpoint (.pt file)",
    )
    parser.add_argument(
        "--baselines",
        type=str,
        default=None,
        help="Path to CSV with pre-computed baseline algorithm results",
    )
    parser.add_argument(
        "--output_dir",
        type=str,
        default=None,
        help="Override output directory for plots",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    if args.output_dir:
        config.setdefault("plotting", {})["output_dir"] = args.output_dir

    evaluate(config, checkpoint_path=args.checkpoint, baselines_csv=args.baselines)


if __name__ == "__main__":
    main()
