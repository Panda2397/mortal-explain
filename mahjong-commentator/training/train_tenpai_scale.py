"""Memory-bounded 20K tenpai training for logistic and pilot-selected MLP models."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import pyarrow.dataset as ds
import torch

from evaluator.defend import _interpolated_open_tenpai
from training.modeling.evaluate import fit_temperature, metrics, sigmoid
from training.modeling.models import DangerMLP
from training.train_tenpai import encode_pydict, feature_names, input_columns


def batches(path: Path, feature_set: str, batch_size: int):
    dataset = ds.dataset(path, format="parquet")
    for batch in dataset.to_batches(
        columns=input_columns(feature_set), batch_size=batch_size,
        batch_readahead=1, fragment_readahead=1,
    ):
        values = batch.to_pydict()
        yield (
            encode_pydict(values, feature_set),
            np.asarray(values["label_structural_tenpai"], dtype=np.float32),
            np.asarray(values["turn_number"], dtype=np.int16),
            np.asarray(values["target_open_meld_count"], dtype=np.int8),
        )


def streaming_stats(path: Path, feature_set: str, batch_size: int):
    total = total_sq = None
    count = positives = 0
    for x, y, _, _ in batches(path, feature_set, batch_size):
        if total is None:
            total = np.zeros(x.shape[1], dtype=np.float64)
            total_sq = np.zeros(x.shape[1], dtype=np.float64)
        total += x.sum(axis=0, dtype=np.float64)
        total_sq += np.square(x, dtype=np.float64).sum(axis=0)
        count += len(y)
        positives += int(y.sum())
    mean = total / count
    variance = np.maximum(total_sq / count - mean * mean, 0.0)
    std = np.sqrt(variance)
    std[std < 1e-7] = 1.0
    return mean.astype(np.float32), std.astype(np.float32), count, positives


def predict(model, path, feature_set, mean, std, device, batch_size):
    logits, labels, turns, calls = [], [], [], []
    model.eval()
    with torch.inference_mode():
        for x, y, turn, call in batches(path, feature_set, batch_size):
            tensor = torch.from_numpy((x - mean) / std).to(device)
            logits.append(model(tensor).detach().cpu().numpy())
            labels.append(y); turns.append(turn); calls.append(call)
    return (np.concatenate(logits), np.concatenate(labels),
            np.concatenate(turns), np.concatenate(calls))


def train_streaming(model, train_path, validation_path, feature_set, mean, std,
                    device, config, batch_size, seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=config["learning_rate"],
        weight_decay=config["weight_decay"])
    criterion = torch.nn.BCEWithLogitsLoss()
    best_loss = float("inf"); best_state = None; stale = 0; history = []
    for epoch in range(1, config["epochs"] + 1):
        model.train(); running = rows = 0
        for x, y, _, _ in batches(train_path, feature_set, batch_size):
            xb = torch.from_numpy((x - mean) / std).to(device)
            yb = torch.from_numpy(y).to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(xb), yb)
            loss.backward(); optimizer.step()
            running += float(loss) * len(y); rows += len(y)
        validation_logits, validation_y, _, _ = predict(
            model, validation_path, feature_set, mean, std, device, batch_size)
        validation_loss = metrics(validation_y, sigmoid(validation_logits))["log_loss"]
        history.append({"epoch": epoch, "train_log_loss": running / rows,
                        "validation_log_loss": validation_loss})
        print(f"epoch {epoch}: train={running / rows:.6f} validation={validation_loss:.6f}",
              flush=True)
        if validation_loss < best_loss - 1e-5:
            best_loss = validation_loss
            best_state = {key: value.detach().cpu().clone()
                          for key, value in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= config["patience"]:
                break
    model.load_state_dict(best_state)
    return model, history, best_loss


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pilot", required=True, type=Path)
    parser.add_argument("--feature-set", choices=("T1", "T2"), required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--batch-size", type=int, default=8192)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    pilot = json.loads(args.pilot.read_text(encoding="utf-8"))
    names = feature_names(args.feature_set)
    mean, std, train_rows, positives = streaming_stats(
        args.data / "train", args.feature_set, args.batch_size)
    if len(mean) != len(names):
        raise ValueError("feature width mismatch")
    prevalence = positives / train_rows
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # A streamed linear logit model is the memory-bounded LR equivalent.
    linear_config = {"learning_rate": 3e-4, "weight_decay": 1e-5,
                     "dropout": 0.0, "epochs": 30, "patience": 4}
    linear = torch.nn.Linear(len(names), 1).to(device)
    class LinearLogit(torch.nn.Module):
        def __init__(self, layer): super().__init__(); self.layer = layer
        def forward(self, x): return self.layer(x).squeeze(-1)
    linear_model = LinearLogit(linear).to(device)
    linear_model, linear_history, _ = train_streaming(
        linear_model, args.data / "train", args.data / "validation",
        args.feature_set, mean, std, device, linear_config, args.batch_size, args.seed)
    lr_val_logits, validation_y, _, _ = predict(
        linear_model, args.data / "validation", args.feature_set,
        mean, std, device, args.batch_size)
    lr_temperature = fit_temperature(lr_val_logits, validation_y)
    lr_test_logits, test_y, turns, calls = predict(
        linear_model, args.data / "test", args.feature_set,
        mean, std, device, args.batch_size)
    lr_probability = sigmoid(lr_test_logits / lr_temperature)

    nn_config = dict(pilot["neural_network"]["selected_config"])
    nn_config["epochs"] = min(int(nn_config.get("epochs", 50)), 30)
    nn_config["patience"] = int(nn_config.get("patience", 5))
    nn_model = DangerMLP(len(names), nn_config["dropout"]).to(device)
    nn_model, nn_history, _ = train_streaming(
        nn_model, args.data / "train", args.data / "validation",
        args.feature_set, mean, std, device, nn_config, args.batch_size, args.seed)
    nn_val_logits, validation_y, _, _ = predict(
        nn_model, args.data / "validation", args.feature_set,
        mean, std, device, args.batch_size)
    nn_temperature = fit_temperature(nn_val_logits, validation_y)
    nn_test_logits, test_y, turns, calls = predict(
        nn_model, args.data / "test", args.feature_set,
        mean, std, device, args.batch_size)
    nn_probability = sigmoid(nn_test_logits / nn_temperature)
    constant = np.full(len(test_y), prevalence)
    houou = np.asarray([_interpolated_open_tenpai(t, c)
                        for t, c in zip(turns, calls)])

    result = {
        "feature_set": args.feature_set, "seed": args.seed,
        "feature_count": len(names), "rows": {"train": train_rows,
        "validation": len(validation_y), "test": len(test_y)},
        "training_prevalence": prevalence,
        "scale_method": "streamed_all_rows_all_games",
        "linear_logistic": {"configuration": linear_config,
            "temperature": lr_temperature, "history": linear_history,
            "test": metrics(test_y, lr_probability)},
        "neural_network": {"configuration": nn_config,
            "temperature": nn_temperature, "history": nn_history,
            "test": metrics(test_y, nn_probability)},
        "baselines": {"historical_constant": metrics(test_y, constant),
            "houou_turn_call_heuristic": metrics(test_y, houou)},
        "lightgbm_status": "not_run_at_20k: dense 923-input materialization exceeds safe disk/RAM budget",
        "total_seconds": time.perf_counter() - started,
    }
    torch.save({"state_dict": linear_model.state_dict(), "input_dim": len(names),
                "config": linear_config}, args.output / "linear_logistic.pt")
    torch.save({"state_dict": nn_model.state_dict(), "input_dim": len(names),
                "config": nn_config}, args.output / "mlp.pt")
    joblib.dump({"mean": mean, "std": std, "feature_names": names},
                args.output / "preprocessing.joblib")
    np.savez_compressed(args.output / "test_predictions.npz", labels=test_y,
                        constant=constant, houou=houou, logistic=lr_probability,
                        neural=nn_probability)
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
