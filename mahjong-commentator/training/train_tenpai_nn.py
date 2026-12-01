"""Run the predeclared 18-trial T1/T2 neural-network validation search."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import torch

from training.modeling.evaluate import fit_temperature, metrics, sigmoid
from training.modeling.models import DangerMLP
from training.train_f1 import _predict_mlp, train_mlp
from training.train_tenpai import load_split, standardized


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--batch-size", type=int, default=8192)
    parser.add_argument("--feature-set", choices=("T1", "T2", "T3"), default="T1")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    checkpoints = args.output / "nn_checkpoints"
    checkpoints.mkdir(exist_ok=True)
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)

    raw = {split: load_split(args.data / split, args.feature_set)
           for split in ("train", "validation", "test")}
    x, _, _ = standardized(raw)
    y = {split: values["y"] for split, values in raw.items()}
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    configs = [
        {"learning_rate": lr, "weight_decay": wd, "dropout": dropout,
         "batch_size": args.batch_size, "epochs": 50, "patience": 5}
        for lr in (1e-4, 3e-4, 1e-3)
        for wd in (0.0, 1e-5, 1e-4)
        for dropout in (0.0, 0.1)
    ]
    trials = []
    best = None
    started = time.perf_counter()
    for index, config in enumerate(configs):
        model_file = checkpoints / f"nn_{index:02d}.pt"
        trial_file = checkpoints / f"nn_{index:02d}.json"
        model = DangerMLP(x["train"].shape[1], config["dropout"]).to(device)
        if model_file.exists() and trial_file.exists():
            trial = json.loads(trial_file.read_text(encoding="utf-8"))
            model.load_state_dict(torch.load(model_file, map_location=device))
            print(f"resumed NN {index + 1}/18", flush=True)
        else:
            print(f"training NN {index + 1}/18: {config}", flush=True)
            trial_started = time.perf_counter()
            model, history, validation_loss = train_mlp(
                x["train"], y["train"], x["validation"], y["validation"],
                config=config, device=device, seed=args.seed,
            )
            trial = {
                "config": config, "history": history,
                "best_validation_log_loss": validation_loss,
                "seconds": time.perf_counter() - trial_started,
            }
            torch.save(model.state_dict(), model_file)
            trial_file.write_text(json.dumps(trial, indent=2), encoding="utf-8")
        trials.append(trial)
        loss = trial["best_validation_log_loss"]
        if best is None or loss < best[0]:
            best = (loss, model, config, index)
        print(f"finished NN {index + 1}/18: val={loss:.6f}", flush=True)

    model = best[1]
    validation_logits = _predict_mlp(model, x["validation"], device, args.batch_size)
    temperature = fit_temperature(validation_logits, y["validation"])
    test_started = time.perf_counter()
    test_logits = _predict_mlp(model, x["test"], device, args.batch_size)
    inference_seconds = time.perf_counter() - test_started
    probability = sigmoid(test_logits / temperature)
    nn_result = {
        "device": str(device), "search_trials": 18,
        "selected_trial": best[3] + 1, "selected_config": best[2],
        "selected_validation_log_loss_raw": best[0],
        "temperature": temperature, "trials": trials,
        "test_raw": metrics(y["test"], sigmoid(test_logits)),
        "test_calibrated": metrics(y["test"], probability),
        "inference_seconds": inference_seconds,
        "microseconds_per_row": 1e6 * inference_seconds / len(probability),
        "total_seconds": time.perf_counter() - started,
    }
    torch.save({"state_dict": model.state_dict(), "input_dim": x["train"].shape[1],
                "config": best[2]}, args.output / "mlp.pt")
    results_file = args.output / "results.json"
    results = json.loads(results_file.read_text(encoding="utf-8"))
    results["neural_network"] = nn_result
    results_file.write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    prediction_file = args.output / "test_predictions.npz"
    prior = np.load(prediction_file)
    values = {name: prior[name] for name in prior.files}
    values["neural"] = probability
    values["neural_logits"] = test_logits
    np.savez_compressed(prediction_file, **values)
    print(json.dumps({
        "selected_trial": best[3] + 1, "selected_config": best[2],
        "temperature": temperature,
        "test_calibrated": nn_result["test_calibrated"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
