"""Train and evaluate LR and MLP models on strict F1v2 Parquet."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from training.modeling.data import Standardizer, feature_names, load_split
from training.modeling.evaluate import (
    evaluation_subsets, fit_temperature, metrics, safe_selection_rate, sigmoid,
)
from training.modeling.models import DangerMLP


def _logits_lr(model, x):
    return model.decision_function(x).astype(np.float32)


def _predict_mlp(model, x, device, batch_size):
    model.eval()
    output = []
    with torch.no_grad():
        for start in range(0, len(x), batch_size):
            batch = torch.from_numpy(x[start:start + batch_size]).to(device)
            output.append(model(batch).cpu().numpy())
    return np.concatenate(output)


class BlockShuffleBatchSampler:
    """Shuffle large contiguous blocks while reading mapped rows sequentially."""

    def __init__(self, rows: int, batch_size: int, generator, block_batches: int = 64):
        self.rows = rows
        self.batch_size = batch_size
        self.generator = generator
        self.block_rows = batch_size * block_batches

    def __len__(self):
        return (self.rows + self.batch_size - 1) // self.batch_size

    def __iter__(self):
        blocks = (self.rows + self.block_rows - 1) // self.block_rows
        for block in torch.randperm(blocks, generator=self.generator).tolist():
            block_start = block * self.block_rows
            block_stop = min(block_start + self.block_rows, self.rows)
            for start in range(block_start, block_stop, self.batch_size):
                yield range(start, min(start + self.batch_size, block_stop))


def train_mlp(x_train, y_train, x_val, y_val, *, config, device, seed):
    torch.manual_seed(seed)
    model = DangerMLP(x_train.shape[1], config["dropout"]).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=config["learning_rate"],
        weight_decay=config["weight_decay"],
    )
    loss_function = nn.BCEWithLogitsLoss()
    generator = torch.Generator().manual_seed(seed)
    loader = DataLoader(
        TensorDataset(torch.from_numpy(x_train), torch.from_numpy(y_train)),
        batch_sampler=BlockShuffleBatchSampler(
            len(y_train), config["batch_size"], generator),
        pin_memory=device.type == "cuda",
    )
    best = None
    best_loss = float("inf")
    patience = 0
    history = []
    for epoch in range(config["epochs"]):
        model.train()
        total = 0.0
        for x_batch, y_batch in loader:
            x_batch = x_batch.to(device, non_blocking=True)
            y_batch = y_batch.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_function(model(x_batch), y_batch)
            loss.backward()
            optimizer.step()
            total += loss.detach().item() * len(y_batch)
        val_logits = _predict_mlp(model, x_val, device, config["batch_size"])
        val_loss = metrics(y_val, sigmoid(val_logits))["log_loss"]
        history.append({"epoch": epoch + 1, "train_loss": total / len(y_train),
                        "validation_log_loss": val_loss})
        print(f"  epoch {epoch + 1}: train={total / len(y_train):.6f} "
              f"validation={val_loss:.6f}", flush=True)
        if val_loss < best_loss - 1e-6:
            best_loss = val_loss
            best = {name: value.detach().cpu().clone()
                    for name, value in model.state_dict().items()}
            patience = 0
        else:
            patience += 1
            if patience >= config["patience"]:
                break
    model.load_state_dict(best)
    return model, history, best_loss


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mode", choices=("smoke", "full"), default="full")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--batch-size", type=int, default=2048)
    parser.add_argument("--lr-solver", choices=("saga", "lbfgs"), default="saga")
    parser.add_argument(
        "--models", choices=("all", "nn"), default="all",
        help="Train both LR and NN models, or only the 18-trial NN search.",
    )
    parser.add_argument(
        "--feature-set", choices=("F1", "F2", "F2C", "F3C"), default="F1")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    checkpoints = args.output / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    identity = {"data": str(args.data.resolve()), "mode": args.mode,
                "seed": args.seed, "batch_size": args.batch_size,
                "lr_solver": args.lr_solver, "feature_set": args.feature_set,
                "models": args.models}
    identity_path = args.output / "run_identity.json"
    if identity_path.exists():
        if json.loads(identity_path.read_text(encoding="utf-8")) != identity:
            parser.error("existing output belongs to a different run configuration")
    else:
        identity_path.write_text(json.dumps(identity, indent=2), encoding="utf-8")
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)

    started = time.perf_counter()
    encoded_dir = args.output / "encoded"
    scaled_marker = encoded_dir / "scaled.json"
    scaled_ready = scaled_marker.exists()
    raw = {
        split: load_split(
            args.data / split, encoded_dir / split,
            include_ids=split == "test", rebuild=not scaled_ready,
            feature_set=args.feature_set,
        )
        for split in ("train", "validation", "test")
    }
    print(f"loaded rows: " + ", ".join(
        f"{split}={len(value.y)}" for split, value in raw.items()), flush=True)
    preprocessing_path = args.output / "preprocessing.json"
    if scaled_ready:
        scaler = Standardizer.load(preprocessing_path)
    else:
        scaler = Standardizer.fit(raw["train"].x, args.feature_set)
        for split, value in raw.items():
            print(f"standardizing {split} in place", flush=True)
            scaler.transform_inplace(value.x)
        scaler.save(preprocessing_path, args.feature_set)
        encoded_dir.mkdir(exist_ok=True)
        scaled_marker.write_text(json.dumps({"complete": True}), encoding="utf-8")
    x = {split: value.x for split, value in raw.items()}
    y = {split: value.y for split, value in raw.items()}

    cs = [] if args.models == "nn" else (
        [1.0] if args.mode == "smoke" else [0.01, 0.1, 1.0, 10.0])
    lr_trials = []
    best_lr = None
    for c in cs:
        key = str(c).replace(".", "p")
        model_path = checkpoints / f"lr_C_{key}.joblib"
        trial_path = checkpoints / f"lr_C_{key}.json"
        if model_path.exists() and trial_path.exists():
            model = joblib.load(model_path)
            trial = json.loads(trial_path.read_text(encoding="utf-8"))
            print(f"resumed LR C={c}", flush=True)
        else:
            print(f"training LR C={c}", flush=True)
            model = LogisticRegression(C=c, solver=args.lr_solver, max_iter=200,
                                       random_state=args.seed)
            trial_start = time.perf_counter(); model.fit(x["train"], y["train"])
            logits = _logits_lr(model, x["validation"])
            score = metrics(y["validation"], sigmoid(logits))
            trial = {"C": c, "seconds": time.perf_counter()-trial_start,
                     "validation": score, "iterations": model.n_iter_.tolist()}
            joblib.dump(model, model_path)
            trial_path.write_text(json.dumps(trial, indent=2), encoding="utf-8")
        score = trial["validation"]
        lr_trials.append(trial)
        if best_lr is None or score["log_loss"] < best_lr[0]:
            best_lr = (score["log_loss"], model, c)
    lr_test_logits = lr_temperature = lr_inference_seconds = None
    if best_lr is not None:
        lr_model = best_lr[1]
        lr_val_logits = _logits_lr(lr_model, x["validation"])
        lr_temperature = fit_temperature(lr_val_logits, y["validation"])
        lr_inference_start = time.perf_counter()
        lr_test_logits = _logits_lr(lr_model, x["test"])
        lr_inference_seconds = time.perf_counter() - lr_inference_start
        joblib.dump(lr_model, args.output / "logistic_regression.joblib")
        (args.output / "logistic_coefficients.json").write_text(json.dumps({
            "intercept": float(lr_model.intercept_[0]),
            "coefficients": [
                {"feature": name, "coefficient": float(coefficient)}
                for name, coefficient in zip(
                    feature_names(args.feature_set), lr_model.coef_[0])
            ],
        }, indent=2), encoding="utf-8")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if args.mode == "smoke":
        configs = [{"learning_rate": 3e-4, "weight_decay": 1e-5,
                    "dropout": 0.1, "batch_size": args.batch_size,
                    "epochs": 3, "patience": 2}]
    else:
        configs = [
            {"learning_rate": lr, "weight_decay": wd, "dropout": dropout,
             "batch_size": args.batch_size, "epochs": 50, "patience": 5}
            for lr in (1e-4, 3e-4, 1e-3)
            for wd in (0.0, 1e-5, 1e-4)
            for dropout in (0.0, 0.1)
        ]
    nn_trials, best_nn = [], None
    for index, config in enumerate(configs):
        model_path = checkpoints / f"nn_{index:02d}.pt"
        trial_path = checkpoints / f"nn_{index:02d}.json"
        if model_path.exists() and trial_path.exists():
            trial = json.loads(trial_path.read_text(encoding="utf-8"))
            model = DangerMLP(x["train"].shape[1], config["dropout"]).to(device)
            model.load_state_dict(torch.load(model_path, map_location=device))
            val_loss = trial["best_validation_log_loss"]
            history = trial["history"]
            print(f"resumed NN {index + 1}/{len(configs)}", flush=True)
        else:
            print(f"training NN {index + 1}/{len(configs)}: {config}", flush=True)
            trial_start = time.perf_counter()
            model, history, val_loss = train_mlp(
                x["train"], y["train"], x["validation"], y["validation"],
                config=config, device=device, seed=args.seed,
            )
            trial = {"config": config, "seconds": time.perf_counter()-trial_start,
                     "best_validation_log_loss": val_loss, "history": history}
            torch.save(model.state_dict(), model_path)
            trial_path.write_text(json.dumps(trial, indent=2), encoding="utf-8")
            print(f"finished NN {index + 1}/{len(configs)}: val log loss={val_loss:.6f}",
                  flush=True)
        nn_trials.append(trial)
        if best_nn is None or val_loss < best_nn[0]:
            best_nn = (val_loss, model, config, history)
    nn_model = best_nn[1]
    nn_val_logits = _predict_mlp(nn_model, x["validation"], device, args.batch_size)
    nn_temperature = fit_temperature(nn_val_logits, y["validation"])
    nn_inference_start = time.perf_counter()
    nn_test_logits = _predict_mlp(nn_model, x["test"], device, args.batch_size)
    nn_inference_seconds = time.perf_counter() - nn_inference_start
    torch.save({"state_dict": nn_model.state_dict(), "input_dim": x["train"].shape[1],
                "config": best_nn[2]}, args.output / "mlp.pt")
    genbutsu_index = feature_names(args.feature_set).index("genbutsu")
    test_genbutsu = x["test"][:, genbutsu_index] > 0.5
    nn_calibrated = sigmoid(nn_test_logits / nn_temperature)

    result = {
        "dataset": str(args.data.resolve()),
        "schema_version": {
            "F1": "f1v2-2.1.0", "F2": "f2-3.0.0", "F2C": "f2c-3.1.0",
            "F3C": "f3c-4.0.0",
        }[args.feature_set],
        "feature_set": args.feature_set,
        "seed": args.seed, "mode": args.mode, "device": str(device),
        "feature_count": len(feature_names(args.feature_set)),
        "feature_hash": hashlib.sha256(
            "\n".join(feature_names(args.feature_set)).encode()).hexdigest(),
        "rows": {split: len(value.y) for split, value in raw.items()},
        "fit_seconds_from_checkpoints": float(
            sum(trial["seconds"] for trial in lr_trials + nn_trials)
        ),
        "mlp": {
            "selected_config": best_nn[2], "temperature": nn_temperature,
            "trials": nn_trials,
            "test_raw": metrics(y["test"], sigmoid(nn_test_logits)),
            "test_calibrated": metrics(y["test"], sigmoid(nn_test_logits/nn_temperature)),
            "test_subsets": evaluation_subsets(
                y["test"], nn_calibrated, raw["test"].decision_ids,
                test_genbutsu),
            "inference_seconds": nn_inference_seconds,
            "microseconds_per_candidate": 1e6 * nn_inference_seconds / len(y["test"]),
            "safe_selection": safe_selection_rate(
                y["test"], sigmoid(nn_test_logits/nn_temperature),
                raw["test"].decision_ids),
        },
        "total_seconds": time.perf_counter() - started,
    }
    predictions = {
        "row_ids": raw["test"].row_ids,
        "decision_ids": raw["test"].decision_ids,
        "labels": y["test"], "nn_logits": nn_test_logits,
    }
    if best_lr is not None:
        lr_calibrated = sigmoid(lr_test_logits / lr_temperature)
        result["logistic_regression"] = {
            "selected_C": best_lr[2], "temperature": lr_temperature,
            "trials": lr_trials,
            "test_raw": metrics(y["test"], sigmoid(lr_test_logits)),
            "test_calibrated": metrics(
                y["test"], sigmoid(lr_test_logits / lr_temperature)),
            "test_subsets": evaluation_subsets(
                y["test"], lr_calibrated, raw["test"].decision_ids,
                test_genbutsu),
            "inference_seconds": lr_inference_seconds,
            "microseconds_per_candidate": (
                1e6 * lr_inference_seconds / len(y["test"])),
            "safe_selection": safe_selection_rate(
                y["test"], lr_calibrated, raw["test"].decision_ids),
        }
        predictions["lr_logits"] = lr_test_logits
    np.savez_compressed(args.output / "test_predictions.npz", **predictions)
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
