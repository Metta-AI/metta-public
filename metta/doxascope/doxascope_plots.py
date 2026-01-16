"""
Doxascope Analysis Plots

Functions to produce predictions, and generate plots.
Includes per-timestep accuracy heatmaps where color = accuracy and
cell annotation = sample count for that relative location.
"""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
import numpy as np
import torch
from torch.utils.data import DataLoader

from .doxascope_data import (
    get_class_id_to_pos_map,
    get_num_classes_for_manhattan_distance,
    get_num_classes_for_quadrant_granularity,
    pos_to_quadrant_class_id,
)

if TYPE_CHECKING:
    from .doxascope_network import DoxascopeNet


def get_predictions(model: "DoxascopeNet", X_test: np.ndarray, device: str):
    """Generates per-head predictions and probabilities for X_test."""
    X_test_tensor = torch.from_numpy(X_test).to(device)
    with torch.no_grad():
        outputs = model(X_test_tensor)
    predicted_indices = [torch.argmax(o, dim=1).cpu().numpy() for o in outputs]
    probabilities = [torch.softmax(o, dim=1).cpu().numpy() for o in outputs]
    return predicted_indices, probabilities


def plot_training_history(history: dict, output_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5))
    ax1.plot(history["train_loss"], label="Train Loss")
    ax1.plot(history["val_loss"], label="Validation Loss")
    ax1.set_title("Training and Validation Loss")
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Loss")
    ax1.legend()

    ax2.plot(history["train_acc"], label="Train Accuracy")
    ax2.plot(history["val_acc"], label="Validation Accuracy")
    ax2.set_title("Training and Validation Accuracy")
    ax2.set_xlabel("Epoch")
    ax2.set_ylabel("Accuracy (%)")
    ax2.legend()

    fig.suptitle("Training History")
    plt.tight_layout(rect=(0, 0.03, 1, 0.95))
    plt.savefig(output_path)
    plt.close()


def plot_multistep_accuracy(test_results: dict, output_path: Path, baseline_results: Optional[dict] = None):
    timesteps = test_results["timesteps"]
    accuracies = test_results["test_accuracy_per_step"]

    plt.figure(figsize=(10, 6))
    plt.plot(timesteps, accuracies, marker="o", linestyle="-", label="Doxascope")

    if baseline_results:
        baseline_accuracies = baseline_results["test_accuracy_per_step"]
        plt.plot(timesteps, baseline_accuracies, marker="x", linestyle="--", label="Random Baseline")

    plt.title("Test Accuracy per Timestep")
    plt.xlabel("Timestep Relative to Present")
    plt.ylabel("Accuracy (%)")
    plt.grid(True, which="both", linestyle="--", linewidth=0.5)
    plt.legend()
    if timesteps:
        plt.xticks(timesteps)
    plt.savefig(output_path)
    plt.close()


def _per_class_accuracy_and_counts(
    y_true: np.ndarray, y_pred: np.ndarray, num_classes: int
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute per-class accuracy and counts for a single head.

    Returns:
        acc_per_class: float array [num_classes]
        count_per_class: int array [num_classes]
    """
    count_per_class = np.bincount(y_true, minlength=num_classes)
    correct_mask = (y_true == y_pred).astype(np.int32)
    correct_per_class = np.bincount(y_true, weights=correct_mask, minlength=num_classes)
    with np.errstate(divide="ignore", invalid="ignore"):
        acc_per_class = np.where(count_per_class > 0, correct_per_class / count_per_class, 0.0)
    return acc_per_class.astype(np.float32), count_per_class.astype(np.int64)


def plot_accuracy_heatmaps_per_timestep(
    model: "DoxascopeNet",
    X_test: np.ndarray,
    y_test: np.ndarray,
    device: str,
    output_dir: Path,
):
    """Generate a heatmap per timestep head where color=accuracy and text=count.
    For head with timestep k, we build a (2|k|+1)×(2|k|+1) grid over (dr, dc).
    Non-reachable cells (|dr|+|dc|>|k|) are masked to NaN.
    """
    preds, _ = get_predictions(model, X_test, device)
    timesteps: List[int] = model.head_timesteps  # type: ignore[attr-defined]
    granularity = model.config.get("granularity", "exact")

    for head_idx, k in enumerate(timesteps):
        d = abs(k)
        if d == 0:
            continue

        y_true_head = y_test[:, head_idx]
        y_pred_head = preds[head_idx]

        size = 2 * d + 1
        fig, ax = plt.subplots(figsize=(8, 8))

        if granularity == "exact":
            num_classes = get_num_classes_for_manhattan_distance(d)
            acc_c, cnt_c = _per_class_accuracy_and_counts(y_true_head, y_pred_head, num_classes)
            class_id_to_pos = get_class_id_to_pos_map(d)

            acc_grid = np.full((size, size), np.nan, dtype=np.float32)
            cnt_grid = np.zeros((size, size), dtype=np.int64)

            for class_id, (dr, dc) in class_id_to_pos.items():
                r, c = d + dr, d + dc
                acc_grid[r, c] = acc_c[class_id]
                cnt_grid[r, c] = cnt_c[class_id]

            im = ax.imshow(acc_grid, cmap="viridis", vmin=0.0, vmax=1.0)
            for r in range(size):
                for c in range(size):
                    if not np.isnan(acc_grid[r, c]):
                        ax.text(c, r, str(cnt_grid[r, c]), ha="center", va="center", color="white", fontsize=8)

        elif granularity == "quadrant":
            num_quad_classes = get_num_classes_for_quadrant_granularity(k)
            # y_true_head and y_pred_head are already in quadrant space
            acc_q, cnt_q = _per_class_accuracy_and_counts(y_true_head, y_pred_head, num_quad_classes)

            acc_grid = np.full((size, size), np.nan, dtype=np.float32)
            for r in range(size):
                for c in range(size):
                    dr, dc = r - d, c - d
                    if abs(dr) + abs(dc) <= d:
                        quad_id = pos_to_quadrant_class_id(dr, dc)
                        if quad_id < len(acc_q):
                            acc_grid[r, c] = acc_q[quad_id]

            im = ax.imshow(acc_grid, cmap="viridis", vmin=0.0, vmax=1.0)

            # Annotate quadrants
            for quad_id, count in enumerate(cnt_q):
                if count > 0:
                    # Find all grid cells that belong to this quadrant
                    quad_cells = []
                    for r in range(size):
                        for c in range(size):
                            dr, dc = r - d, c - d
                            if abs(dr) + abs(dc) <= d and pos_to_quadrant_class_id(dr, dc) == quad_id:
                                quad_cells.append((r, c))

                    if not quad_cells:
                        continue

                    # Find a representative center for annotation
                    rows, cols = zip(*quad_cells, strict=True)
                    center_r, center_c = np.mean(rows), np.mean(cols)

                    ax.text(
                        center_c,
                        center_r - 0.15,
                        str(count),
                        ha="center",
                        va="center",
                        color="white",
                        weight="bold",
                        fontsize=10,
                    )
                    ax.text(
                        center_c,
                        center_r + 0.15,
                        f"({acc_q[quad_id]:.1%})",
                        ha="center",
                        va="center",
                        color="white",
                        fontsize=8,
                    )
        else:
            raise ValueError(f"Unknown granularity: {granularity}")

        # Draw grid lines between cells
        for i in range(size + 1):
            ax.axvline(i - 0.5, color="gray", linewidth=0.5)
            ax.axhline(i - 0.5, color="gray", linewidth=0.5)

        ax.set_title(f"Accuracy Heatmap (timestep {k}, granularity: {granularity})")
        ax.set_xticks(range(size))
        ax.set_yticks(range(size))
        ax.set_xticklabels([str(i) for i in range(-d, d + 1)])
        ax.set_yticklabels([str(i) for i in range(-d, d + 1)])
        ax.set_xlabel("dc (columns)")
        ax.set_ylabel("dr (rows)")

        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="Accuracy")
        plt.tight_layout()
        sign = "+" if k > 0 else ""
        out_path = output_dir / f"acc_heatmap_t{sign}{k}.png"
        plt.savefig(out_path)
        plt.close(fig)


def _compute_inventory_accuracy_by_time(
    model: "DoxascopeNet",
    test_loader: DataLoader,
    device: str,
) -> Tuple[Dict[int, Tuple[int, int]], np.ndarray]:
    """
    Compute inventory prediction accuracy per time-to-change bucket.

    Returns:
        accuracy_stats: Dict mapping time_to_change -> (correct, total)
        time_to_change: Array of all time_to_change values
    """
    num_location_heads = len(model.head_timesteps)

    all_predictions = []
    all_targets = []
    all_time_to_change = []

    model.eval()
    with torch.no_grad():
        for batch in test_loader:
            batch_x = batch["X"].to(device)
            outputs = model(batch_x)

            inv_output = outputs[num_location_heads]
            inv_pred = inv_output.argmax(dim=1).cpu().numpy()

            all_predictions.append(inv_pred)
            all_targets.append(batch["y_inventory"].numpy())
            if "time_to_change" in batch:
                all_time_to_change.append(batch["time_to_change"].numpy())

    if not all_predictions or not all_time_to_change:
        return {}, np.array([])

    predictions = np.concatenate(all_predictions, axis=0)
    targets = np.concatenate(all_targets, axis=0)
    time_to_change = np.concatenate(all_time_to_change, axis=0)

    unique_times = sorted(set(time_to_change))
    accuracy_stats: Dict[int, Tuple[int, int]] = {}

    for t in unique_times:
        mask = time_to_change == t
        preds_t = predictions[mask]
        targets_t = targets[mask]
        correct = (preds_t == targets_t).sum()
        total = len(preds_t)
        accuracy_stats[t] = (int(correct), int(total))

    return accuracy_stats, time_to_change


def plot_inventory_accuracy_by_time_to_change(
    model: "DoxascopeNet",
    test_loader: DataLoader,
    device: str,
    resource_names: List[str],
    output_path: Path,
    baseline_model: Optional["DoxascopeNet"] = None,
):
    """
    Generates a plot of inventory prediction accuracy vs time-to-change.

    This is a single-class prediction task: given a memory vector, predict which
    item will change next. Accuracy = % of samples where predicted class matches true class.

    Expected behavior: higher accuracy for imminent changes (t=1,2,3), lower for distant ones.

    Y-axis: accuracy (%)
    X-axis: timesteps until the predicted change occurs
    """
    if "inventory" not in model.prediction_types:
        return

    # Compute main model accuracy
    accuracy_stats, time_to_change = _compute_inventory_accuracy_by_time(model, test_loader, device)

    if len(time_to_change) == 0:
        print("No time_to_change data available for inventory accuracy plot.")
        return

    unique_times = sorted(set(time_to_change))

    # Create the plot
    plt.figure(figsize=(12, 7))

    # Plot main model accuracy curve
    times = []
    accuracies = []
    sample_counts = []

    for t in unique_times:
        if t in accuracy_stats:
            correct, total = accuracy_stats[t]
            if total > 0:
                times.append(t)
                accuracies.append(100.0 * correct / total)
                sample_counts.append(total)

    if times:
        plt.plot(
            times,
            accuracies,
            marker="o",
            linestyle="-",
            color="steelblue",
            linewidth=2,
            markersize=6,
            label="Main Model",
        )

    # Plot baseline model accuracy if available
    if baseline_model is not None:
        baseline_stats, _ = _compute_inventory_accuracy_by_time(baseline_model, test_loader, device)

        baseline_times = []
        baseline_accuracies = []

        for t in unique_times:
            if t in baseline_stats:
                correct, total = baseline_stats[t]
                if total > 0:
                    baseline_times.append(t)
                    baseline_accuracies.append(100.0 * correct / total)

        if baseline_times:
            plt.plot(
                baseline_times,
                baseline_accuracies,
                marker="x",
                linestyle="--",
                color="red",
                linewidth=1.5,
                markersize=5,
                label="Baseline (random inputs)",
            )

    num_items = len(resource_names)
    plt.xlabel("Timesteps Until Inventory Change")
    plt.ylabel("Accuracy (%)")
    plt.title(
        "Inventory Change Prediction: Accuracy vs Time to Change\n"
        f"(Predicting which of {num_items} items will change next)"
    )
    plt.grid(True, which="both", linestyle="--", linewidth=0.5, alpha=0.7)
    plt.legend(loc="best", framealpha=0.9)

    # Limit x-axis to reasonable range (trim sparse high-time regions)
    if times:
        good_times = [t for t, n in zip(times, sample_counts, strict=False) if n >= 10]
        if good_times:
            plt.xlim(0, max(good_times) + 5)

    plt.ylim(0, 105)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()
    print(f"Inventory accuracy plot saved to {output_path}")


def generate_all_plots(
    output_dir: Path,
    device: str,
    model: "DoxascopeNet",
    history: Dict,
    test_results: Dict,
    test_loader: DataLoader,
    is_baseline: bool = False,
    resource_names: Optional[List[str]] = None,
    baseline_model: Optional["DoxascopeNet"] = None,
):
    """Generates all analysis plots for a training run."""
    if is_baseline:
        return

    analysis_dir = output_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    print(f"Generating analysis plots in: {analysis_dir}")

    # Extract test data from loader for heatmaps
    X_test_list, y_location_list = [], []
    for batch in test_loader:
        X_test_list.append(batch["X"].cpu().numpy())
        y_location_list.append(batch["y_location"].cpu().numpy())
    X_test = np.concatenate(X_test_list, axis=0)
    y_location = np.concatenate(y_location_list, axis=0)

    # Plot training history for the main model
    plot_training_history(history, analysis_dir / "training_history.png")

    # Plot multistep accuracy, including baseline if available
    baseline_results = None
    baseline_results_path = output_dir / "test_results_baseline.json"
    if baseline_results_path.exists():
        with open(baseline_results_path, "r") as f:
            baseline_results = json.load(f)
    plot_multistep_accuracy(
        test_results,
        analysis_dir / "multistep_accuracy_comparison.png",
        baseline_results=baseline_results,
    )

    # Plot heatmaps for the main model (location predictions only)
    if "location" in model.prediction_types:
        plot_accuracy_heatmaps_per_timestep(model, X_test, y_location, device, analysis_dir)

    # Plot inventory accuracy by time-to-change
    if "inventory" in model.prediction_types and resource_names:
        plot_inventory_accuracy_by_time_to_change(
            model,
            test_loader,
            device,
            resource_names,
            analysis_dir / "inventory_accuracy_by_time.png",
            baseline_model=baseline_model,
        )

    print(f"Successfully generated plots for run in {output_dir.name}")


def plot_multi_agent_accuracy(
    output_dir: Path,
    test_results: Dict,
    history: Dict,
    head_timesteps: List[int],
):
    """
    Generate plots for multi-agent position prediction experiment.

    Creates:
    1. Accuracy comparison plot: Self vs Other-agent prediction by timestep
    2. Training history plot: Self and Other accuracy over epochs
    """
    analysis_dir = output_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    print(f"Generating multi-agent analysis plots in: {analysis_dir}")

    # --- Plot 1: Accuracy Comparison by Timestep ---
    fig, ax = plt.subplots(figsize=(12, 7))

    # Self-prediction accuracy
    if "self_prediction" in test_results and test_results["self_prediction"]:
        self_data = test_results["self_prediction"]
        timesteps = self_data.get("timesteps", head_timesteps)
        self_acc = self_data.get("accuracy_per_step", [])
        num_samples = self_data.get("num_samples", 0)

        if self_acc:
            ax.plot(
                timesteps,
                self_acc,
                marker="o",
                linestyle="-",
                linewidth=2,
                markersize=8,
                color="steelblue",
                label=f"Self (n={num_samples:,})",
            )

    # Other-agent prediction accuracy (all)
    if "other_prediction" in test_results and test_results["other_prediction"]:
        other_data = test_results["other_prediction"]
        timesteps = other_data.get("timesteps", head_timesteps)
        other_acc = other_data.get("accuracy_per_step_all", [])
        num_samples = other_data.get("num_samples_total", 0)

        if other_acc:
            ax.plot(
                timesteps,
                other_acc,
                marker="s",
                linestyle="-",
                linewidth=2,
                markersize=8,
                color="darkorange",
                label=f"Other - all (n={num_samples:,})",
            )

        # Per-policy accuracy (if available)
        by_policy = other_data.get("by_policy", {})
        colors = plt.cm.Set2(np.linspace(0, 1, max(len(by_policy), 1)))

        for i, (policy_idx, policy_data) in enumerate(by_policy.items()):
            policy_uri = policy_data.get("policy_uri", f"policy_{policy_idx}")
            policy_acc = policy_data.get("accuracy_per_step", [])
            policy_samples = policy_data.get("num_samples", 0)

            # Shorten policy URI for display
            short_name = policy_uri.split("/")[-1] if "/" in policy_uri else policy_uri
            if len(short_name) > 25:
                short_name = short_name[:22] + "..."

            if policy_acc:
                ax.plot(
                    timesteps,
                    policy_acc,
                    marker="^",
                    linestyle="--",
                    linewidth=1.5,
                    markersize=6,
                    color=colors[i],
                    alpha=0.8,
                    label=f"Other - {short_name} (n={policy_samples:,})",
                )

    ax.set_xlabel("Timestep Relative to Present", fontsize=12)
    ax.set_ylabel("Accuracy (%)", fontsize=12)
    ax.set_title("Multi-Agent Position Prediction: Self vs Other Agents", fontsize=14)
    ax.grid(True, which="both", linestyle="--", linewidth=0.5, alpha=0.7)
    ax.legend(loc="best", framealpha=0.9, fontsize=10)

    if head_timesteps:
        ax.set_xticks(head_timesteps)

    ax.set_ylim(0, 105)

    plt.tight_layout()
    plt.savefig(analysis_dir / "multi_agent_accuracy_comparison.png", dpi=150)
    plt.close(fig)
    print(f"Saved: {analysis_dir / 'multi_agent_accuracy_comparison.png'}")

    # --- Plot 2: Training History ---
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # Loss plot
    ax1 = axes[0]
    if "train_loss" in history:
        ax1.plot(history["train_loss"], label="Train Loss", color="steelblue")
    if "val_loss" in history:
        ax1.plot(history["val_loss"], label="Val Loss", color="darkorange")
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Loss")
    ax1.set_title("Training Loss")
    ax1.legend()
    ax1.grid(True, linestyle="--", alpha=0.7)

    # Accuracy plot
    ax2 = axes[1]
    if "self_val_acc" in history:
        ax2.plot(history["self_val_acc"], label="Self Val Acc", color="steelblue", linewidth=2)
    if "other_val_acc" in history:
        ax2.plot(history["other_val_acc"], label="Other Val Acc", color="darkorange", linewidth=2)
    ax2.set_xlabel("Epoch")
    ax2.set_ylabel("Accuracy (%)")
    ax2.set_title("Validation Accuracy")
    ax2.legend()
    ax2.grid(True, linestyle="--", alpha=0.7)

    plt.suptitle("Multi-Agent Training History", fontsize=14)
    plt.tight_layout(rect=(0, 0.03, 1, 0.95))
    plt.savefig(analysis_dir / "multi_agent_training_history.png", dpi=150)
    plt.close(fig)
    print(f"Saved: {analysis_dir / 'multi_agent_training_history.png'}")

    # --- Plot 3: Sample Distribution by Policy (Bar Chart) ---
    if "sample_counts" in test_results and test_results["sample_counts"]:
        sc = test_results["sample_counts"]
        fig, ax = plt.subplots(figsize=(10, 6))

        # Prepare data
        labels = ["Self"]
        counts = [sc.get("total_self_samples", 0)]
        colors_list = ["steelblue"]

        by_policy = sc.get("other_samples_by_policy", {})
        policy_uris = sc.get("policy_uris", {})
        bar_colors = plt.cm.Set2(np.linspace(0, 1, max(len(by_policy), 1)))

        for i, (policy_idx, count) in enumerate(by_policy.items()):
            uri = policy_uris.get(str(policy_idx), f"policy_{policy_idx}")
            short_name = uri.split("/")[-1] if "/" in uri else uri
            if len(short_name) > 20:
                short_name = short_name[:17] + "..."
            labels.append(f"Other\n({short_name})")
            counts.append(count)
            colors_list.append(bar_colors[i])

        x = np.arange(len(labels))
        bars = ax.bar(x, counts, color=colors_list, edgecolor="black", linewidth=0.5)

        # Add count labels on bars
        for bar, count in zip(bars, counts, strict=False):
            height = bar.get_height()
            ax.annotate(
                f"{count:,}",
                xy=(bar.get_x() + bar.get_width() / 2, height),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=10,
            )

        ax.set_xlabel("Prediction Target", fontsize=12)
        ax.set_ylabel("Number of Samples", fontsize=12)
        ax.set_title("Sample Distribution by Prediction Target", fontsize=14)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=10)
        ax.grid(True, axis="y", linestyle="--", alpha=0.7)

        plt.tight_layout()
        plt.savefig(analysis_dir / "multi_agent_sample_distribution.png", dpi=150)
        plt.close(fig)
        print(f"Saved: {analysis_dir / 'multi_agent_sample_distribution.png'}")

    print(f"Multi-agent analysis plots completed.")
