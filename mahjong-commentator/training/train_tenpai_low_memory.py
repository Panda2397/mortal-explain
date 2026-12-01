"""Staged LR/LightGBM tenpai training that never holds all dense splits twice."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import sys
import time
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import lightgbm as lgb
import numpy as np
from sklearn.linear_model import LogisticRegression

from evaluator.defend import _interpolated_open_tenpai
from training.modeling.evaluate import fit_temperature, metrics, sigmoid
from training.train_tenpai import SCHEMA_VERSIONS, feature_names, load_split


def scaled(x, mean, std):
    return ((x - mean) / std).astype(np.float32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--feature-set", choices=("T1", "T2", "T3"), required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--threads", type=int, default=-1)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    names = feature_names(args.feature_set)

    print("loading train for LR", flush=True)
    train = load_split(args.data / "train", args.feature_set)
    mean = train["x"].mean(axis=0, dtype=np.float64)
    std = train["x"].std(axis=0, dtype=np.float64)
    std[std < 1e-7] = 1.0
    train_rate = float(train["y"].mean())
    train_rows = len(train["y"])
    x_train = scaled(train["x"], mean, std)
    y_train = train["y"]
    del train
    gc.collect()

    print("loading validation for LR", flush=True)
    validation = load_split(args.data / "validation", args.feature_set)
    x_validation = scaled(validation["x"], mean, std)
    validation_y = validation["y"]
    validation_rows = len(validation_y)
    del validation
    gc.collect()

    trials = []
    selected = None
    for c in (0.1, 1.0, 10.0):
        trial_started = time.perf_counter()
        model = LogisticRegression(C=c, solver="saga", max_iter=300, tol=1e-4,
                                   random_state=args.seed, n_jobs=args.threads)
        model.fit(x_train, y_train)
        logits = model.decision_function(x_validation)
        temperature = fit_temperature(logits, validation_y)
        validation_metrics = metrics(validation_y, sigmoid(logits / temperature))
        trial = {"C": c, "temperature": temperature,
                 "validation": validation_metrics,
                 "seconds": time.perf_counter() - trial_started}
        trials.append(trial)
        if selected is None or validation_metrics["log_loss"] < selected[0]:
            selected = (validation_metrics["log_loss"], model, trial)
        print(f"LR C={c}: validation={validation_metrics['log_loss']:.6f}", flush=True)
    lr_model, lr_trial = selected[1], selected[2]
    del x_train, x_validation, y_train
    gc.collect()

    print("loading train/validation for LightGBM", flush=True)
    train = load_split(args.data / "train", args.feature_set)
    validation = load_split(args.data / "validation", args.feature_set)
    lgb_model = lgb.LGBMClassifier(
        objective="binary", n_estimators=2000, learning_rate=0.03,
        num_leaves=15, min_child_samples=200, subsample=1.0,
        colsample_bytree=1.0, random_state=args.seed, n_jobs=args.threads)
    lgb_started = time.perf_counter()
    lgb_model.fit(train["x"], train["y"],
                  eval_set=[(validation["x"], validation["y"])],
                  callbacks=[lgb.early_stopping(75), lgb.log_evaluation(100)])
    del train
    gc.collect()
    validation_logits = lgb_model.predict(validation["x"], raw_score=True)
    lgb_temperature = fit_temperature(validation_logits, validation_y)
    lgb_validation = metrics(validation_y, sigmoid(validation_logits / lgb_temperature))
    del validation, validation_logits
    gc.collect()

    print("loading test once", flush=True)
    test = load_split(args.data / "test", args.feature_set)
    test_y = test["y"]
    test_rows = len(test_y)
    lr_logits = lr_model.decision_function(scaled(test["x"], mean, std))
    lr_probability = sigmoid(lr_logits / lr_trial["temperature"])
    lgb_logits = lgb_model.predict(test["x"], raw_score=True)
    lgb_probability = sigmoid(lgb_logits / lgb_temperature)
    constant = np.full(test_rows, train_rate, dtype=np.float64)
    houou = np.asarray([_interpolated_open_tenpai(turn, calls)
                        for turn, calls in zip(test["turn"], test["calls"])])

    result = {
        "schema_version": SCHEMA_VERSIONS[args.feature_set],
        "feature_set": args.feature_set, "seed": args.seed,
        "feature_count": len(names),
        "feature_hash": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "rows": {"train": train_rows, "validation": validation_rows, "test": test_rows},
        "training_prevalence": train_rate,
        "memory_mode": "staged_splits",
        "baselines": {
            "empirical_historical_constant": {"test": metrics(test_y, constant)},
            "houou_turn_call_heuristic": {"test": metrics(test_y, houou)},
        },
        "logistic_regression": {"trials": trials, "selected_C": lr_trial["C"],
            "temperature": lr_trial["temperature"],
            "test": metrics(test_y, lr_probability)},
        "lightgbm": {"best_iteration": lgb_model.best_iteration_,
            "temperature": lgb_temperature, "validation": lgb_validation,
            "test": metrics(test_y, lgb_probability),
            "seconds": time.perf_counter() - lgb_started},
        "total_seconds": time.perf_counter() - started,
    }
    joblib.dump(lr_model, args.output / "logistic_regression.joblib")
    joblib.dump(lgb_model, args.output / "lightgbm.joblib")
    np.savez_compressed(args.output / "preprocessing.npz", mean=mean, std=std,
                        feature_names=np.asarray(names))
    np.savez_compressed(args.output / "test_predictions.npz",
                        row_ids=test["row_ids"], labels=test_y, constant=constant,
                        houou=houou, logistic=lr_probability, lightgbm=lgb_probability)
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"logistic": result["logistic_regression"]["test"],
                      "lightgbm": result["lightgbm"]["test"]}, indent=2))


if __name__ == "__main__":
    main()
