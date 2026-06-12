"""
ANN-MPC Training Script
========================
Trains the ANN-MPC model on CSV motion cueing data.

Usage:
    python scripts/train.py --config config/default_config.yaml
    python scripts/train.py --config config/default_config.yaml --epochs 50 --lr 0.0005
    python scripts/train.py --latex "\\sum_i (x_{t+1,i}^S - \\hat{x}_{t+1,i}^S)^2"
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime

import numpy as np
import torch
import torch.optim as optim
from tqdm import tqdm

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.utils import load_config, set_seed, get_device, build_double_integrator
from src.data_pipeline import DataPipeline
from src.ann_model import ANNMPCModel, model_summary, count_parameters
from src.cost_function import CostFunctionFactory


def get_optimizer(model: torch.nn.Module, config: dict) -> torch.optim.Optimizer:
    """Create optimizer from config."""
    name = config["training"].get("optimizer", "adam").lower()
    lr = config["training"]["learning_rate"]
    wd = config["training"].get("weight_decay", 0.0)

    if name == "adam":
        return optim.Adam(model.parameters(), lr=lr, weight_decay=wd)
    elif name == "adamw":
        return optim.AdamW(model.parameters(), lr=lr, weight_decay=wd)
    elif name == "sgd":
        return optim.SGD(model.parameters(), lr=lr, weight_decay=wd, momentum=0.9)
    elif name == "rmsprop":
        return optim.RMSprop(model.parameters(), lr=lr, weight_decay=wd)
    else:
        raise ValueError(f"Unknown optimizer: {name}. Use adam/adamw/sgd/rmsprop.")


def get_scheduler(optimizer: torch.optim.Optimizer, config: dict):
    """Create learning rate scheduler from config."""
    name = config["training"].get("scheduler", "none").lower()
    epochs = config["training"]["epochs"]

    if name == "cosine":
        return optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    elif name == "step":
        return optim.lr_scheduler.StepLR(optimizer, step_size=epochs // 4, gamma=0.5)
    elif name == "plateau":
        return optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=10, factor=0.5)
    elif name == "none":
        return None
    else:
        raise ValueError(f"Unknown scheduler: {name}. Use cosine/step/plateau/none.")


def train_epoch(
    model: torch.nn.Module,
    dataloader: torch.utils.data.DataLoader,
    cost_fn: torch.nn.Module,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
) -> dict:
    """
    Train for one epoch.

    Returns
    -------
    metrics : dict
        Dictionary with 'total_loss' and component losses averaged over batches.
    """
    model.train()
    epoch_losses = {}
    n_batches = 0

    for batch in dataloader:
        x_D_t = batch["x_D_t"].to(device)
        x_S_t = batch["x_S_t"].to(device)
        u_S_opt = batch["u_S_opt"].to(device)
        x_S_next = batch["x_S_next"].to(device)

        # Forward pass
        predictions = model(x_D_t, x_S_t)

        # Compute loss
        targets = {"x_S_next": x_S_next, "u_S_opt": u_S_opt}
        state = {"x_S_t": x_S_t}
        loss, loss_components = cost_fn(predictions, targets, state)

        # Backward pass
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        # Accumulate losses
        for key, val in loss_components.items():
            if key not in epoch_losses:
                epoch_losses[key] = 0.0
            epoch_losses[key] += val.item() if torch.is_tensor(val) else val
        n_batches += 1

    # Average over batches
    for key in epoch_losses:
        epoch_losses[key] /= n_batches

    return epoch_losses


@torch.no_grad()
def validate_epoch(
    model: torch.nn.Module,
    dataloader: torch.utils.data.DataLoader,
    cost_fn: torch.nn.Module,
    device: torch.device,
) -> dict:
    """
    Validate for one epoch (no gradient computation).

    Returns
    -------
    metrics : dict
        Dictionary with averaged loss components.
    """
    model.eval()
    epoch_losses = {}
    n_batches = 0

    for batch in dataloader:
        x_D_t = batch["x_D_t"].to(device)
        x_S_t = batch["x_S_t"].to(device)
        u_S_opt = batch["u_S_opt"].to(device)
        x_S_next = batch["x_S_next"].to(device)

        predictions = model(x_D_t, x_S_t)
        targets = {"x_S_next": x_S_next, "u_S_opt": u_S_opt}
        state = {"x_S_t": x_S_t}
        loss, loss_components = cost_fn(predictions, targets, state)

        for key, val in loss_components.items():
            if key not in epoch_losses:
                epoch_losses[key] = 0.0
            epoch_losses[key] += val.item() if torch.is_tensor(val) else val
        n_batches += 1

    for key in epoch_losses:
        epoch_losses[key] /= n_batches

    return epoch_losses


def train(config: dict, latex_cost: str = None):
    """
    Full training pipeline.

    Parameters
    ----------
    config : dict
        Configuration dictionary.
    latex_cost : str, optional
        LaTeX cost function formula. Overrides config setting.
    """
    # ---- Setup ----
    seed = config["training"].get("seed", 42)
    set_seed(seed)
    device = get_device()
    print(f"\n{'='*70}")
    print(f"  ANN-MPC Motion Cueing — Training")
    print(f"{'='*70}")
    print(f"  Device: {device}")
    print(f"  Seed: {seed}")

    # ---- Data Pipeline ----
    print(f"\n[1/4] Loading data...")
    pipeline = DataPipeline(config)
    csv_path = config["data"].get("csv_path", "data/sample_training.csv")
    train_loader, val_loader, test_loader = pipeline.prepare(csv_path)
    print(f"  Train batches: {len(train_loader)}")
    print(f"  Val batches:   {len(val_loader)}")
    print(f"  Test batches:  {len(test_loader)}")

    # ---- Model ----
    print(f"\n[2/4] Building model...")
    model = ANNMPCModel(config).to(device)
    summary = model_summary(model, config)
    print(summary)

    # ---- Cost Function ----
    print(f"\n[3/4] Setting up cost function...")
    if latex_cost:
        config["cost_function"]["type"] = "latex"
        config["cost_function"]["latex"] = latex_cost
        print(f"  Using LaTeX cost: {latex_cost[:80]}...")
    cost_fn = CostFunctionFactory.create(config).to(device)
    print(f"  Cost type: {config['cost_function']['type']}")

    # ---- Optimizer & Scheduler ----
    optimizer = get_optimizer(model, config)
    scheduler = get_scheduler(optimizer, config)
    print(f"  Optimizer: {config['training'].get('optimizer', 'adam')}")
    print(f"  Scheduler: {config['training'].get('scheduler', 'none')}")
    print(f"  LR: {config['training']['learning_rate']}")

    # ---- Training Loop ----
    print(f"\n[4/4] Training for {config['training']['epochs']} epochs...")
    epochs = config["training"]["epochs"]
    patience = config["training"].get("early_stopping_patience", 20)
    checkpoint_dir = config["training"].get("checkpoint_dir", "checkpoints")
    os.makedirs(checkpoint_dir, exist_ok=True)

    best_val_loss = float("inf")
    patience_counter = 0
    train_history = []
    val_history = []

    start_time = time.time()

    for epoch in range(1, epochs + 1):
        # Train
        train_metrics = train_epoch(model, train_loader, cost_fn, optimizer, device)
        # Validate
        val_metrics = validate_epoch(model, val_loader, cost_fn, device)

        train_history.append(train_metrics)
        val_history.append(val_metrics)

        # Scheduler step
        if scheduler is not None:
            if isinstance(scheduler, optim.lr_scheduler.ReduceLROnPlateau):
                scheduler.step(val_metrics["total_loss"])
            else:
                scheduler.step()

        current_lr = optimizer.param_groups[0]["lr"]

        # Print progress
        if epoch % max(1, epochs // 20) == 0 or epoch == 1 or epoch == epochs:
            elapsed = time.time() - start_time
            print(
                f"  Epoch {epoch:4d}/{epochs} | "
                f"Train: {train_metrics['total_loss']:.6f} | "
                f"Val: {val_metrics['total_loss']:.6f} | "
                f"LR: {current_lr:.2e} | "
                f"Time: {elapsed:.1f}s"
            )

        # Early stopping
        if val_metrics["total_loss"] < best_val_loss:
            best_val_loss = val_metrics["total_loss"]
            patience_counter = 0
            # Save best model
            checkpoint_path = os.path.join(checkpoint_dir, "best_model.pt")
            torch.save({
                "epoch": epoch,
                "model_state_dict": model.state_dict(),
                "optimizer_state_dict": optimizer.state_dict(),
                "val_loss": best_val_loss,
                "config": config,
                "normalization_params": pipeline.get_normalization_params(),
            }, checkpoint_path)
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"\n  ⚠ Early stopping at epoch {epoch} (patience={patience})")
                break

    total_time = time.time() - start_time
    print(f"\n{'='*70}")
    print(f"  Training complete!")
    print(f"  Best validation loss: {best_val_loss:.6f}")
    print(f"  Total time: {total_time:.1f}s ({total_time/epoch:.2f}s/epoch)")
    print(f"  Checkpoint saved: {checkpoint_path}")
    print(f"{'='*70}")

    # ---- Save training history ----
    history_path = os.path.join(checkpoint_dir, "training_history.json")
    history_data = {
        "train": train_history,
        "val": val_history,
        "best_val_loss": best_val_loss,
        "total_epochs": epoch,
        "total_time_seconds": total_time,
        "config": config,
    }
    with open(history_path, "w") as f:
        json.dump(history_data, f, indent=2, default=str)
    print(f"  History saved: {history_path}")

    # ---- ONNX Export (optional) ----
    if config.get("export", {}).get("onnx", False):
        onnx_path = config["export"].get("onnx_path", "exports/ann_mpc_model.onnx")
        os.makedirs(os.path.dirname(onnx_path) or ".", exist_ok=True)
        model.eval()
        model.to("cpu")
        model.export_onnx(onnx_path)
        print(f"  ONNX exported: {onnx_path}")

    return model, pipeline, train_history, val_history


def main():
    parser = argparse.ArgumentParser(
        description="Train ANN-MPC Motion Cueing Algorithm"
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="config/default_config.yaml",
        help="Path to YAML config file",
    )
    parser.add_argument("--epochs", type=int, default=None, help="Override epochs")
    parser.add_argument("--lr", type=float, default=None, help="Override learning rate")
    parser.add_argument("--batch_size", type=int, default=None, help="Override batch size")
    parser.add_argument("--hidden_size", type=int, default=None, help="Override hidden size")
    parser.add_argument("--alpha", type=float, default=None, help="Override alpha weight")
    parser.add_argument("--latex", type=str, default=None, help="LaTeX cost function formula")
    parser.add_argument("--export_onnx", action="store_true", help="Export model to ONNX")
    parser.add_argument("--csv", type=str, default=None, help="Override CSV data path")

    args = parser.parse_args()

    # Load config
    config = load_config(args.config)

    # Apply CLI overrides
    if args.epochs is not None:
        config["training"]["epochs"] = args.epochs
    if args.lr is not None:
        config["training"]["learning_rate"] = args.lr
    if args.batch_size is not None:
        config["training"]["batch_size"] = args.batch_size
    if args.hidden_size is not None:
        config["model"]["hidden_size"] = args.hidden_size
    if args.alpha is not None:
        config["training"]["alpha_weight"] = args.alpha
    if args.export_onnx:
        config.setdefault("export", {})["onnx"] = True
    if args.csv is not None:
        config["data"]["csv_path"] = args.csv

    train(config, latex_cost=args.latex)


if __name__ == "__main__":
    main()
