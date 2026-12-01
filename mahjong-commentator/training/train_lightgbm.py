"""Train and evaluate LightGBM on an existing defensive feature set."""

from __future__ import annotations

import argparse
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

from training.modeling.data import feature_names, load_split
from training.modeling.evaluate import (
    evaluation_subsets, fit_temperature, metrics, safe_selection_rate, sigmoid,
)


SCHEMAS = {
    "F1": "f1v2-2.1.0", "F2C": "f2c-3.1.0", "F3C": "f3c-4.0.0",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--encoded-cache", required=True, type=Path)
    parser.add_argument("--feature-set", choices=tuple(SCHEMAS), required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--threads", type=int, default=-1)
    parser.add_argument(
        "--use-screened-config", action="store_true",
        help=("Use the LightGBM configuration selected by the 1,000-game "
              "screening study; validation still selects the boosting round."),
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    checkpoints = args.output / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    identity = {
        "data": str(args.data.resolve()),
        "encoded_cache": str(args.encoded_cache.resolve()),
        "feature_set": args.feature_set, "seed": args.seed,
        "use_screened_config": args.use_screened_config,
    }
    identity_path = args.output / "run_identity.json"
    if identity_path.exists():
        if json.loads(identity_path.read_text(encoding="utf-8")) != identity:
            parser.error("existing output belongs to a different run configuration")
    else:
        identity_path.write_text(json.dumps(identity, indent=2), encoding="utf-8")

    started = time.perf_counter()
    splits = {
        split: load_split(
            args.data / split, args.encoded_cache / split,
            include_ids=split == "test", feature_set=args.feature_set,
        )
        for split in ("train", "validation", "test")
    }
    x = {name: value.x for name, value in splits.items()}
    y = {name: value.y for name, value in splits.items()}
    print("loaded " + ", ".join(
        f"{name}={len(value.y)}" for name, value in splits.items()), flush=True)

    grid = (
        [{"num_leaves": 15, "min_child_samples": 200}]
        if args.use_screened_config else [
            {"num_leaves": leaves, "min_child_samples": minimum}
            for leaves in (15, 31, 63) for minimum in (50, 200)
        ]
    )
    trials = []
    best = None
    for index, setting in enumerate(grid):
        model_path = checkpoints / f"lgbm_{index:02d}.joblib"
        trial_path = checkpoints / f"lgbm_{index:02d}.json"
        if model_path.exists() and trial_path.exists():
            model = joblib.load(model_path)
            trial = json.loads(trial_path.read_text(encoding="utf-8"))
            print(f"resumed LightGBM {index + 1}/{len(grid)}", flush=True)
        else:
            print(f"training LightGBM {index + 1}/{len(grid)}: {setting}", flush=True)
            model = lgb.LGBMClassifier(
                objective="binary", n_estimators=2000, learning_rate=0.05,
                num_leaves=setting["num_leaves"],
                min_child_samples=setting["min_child_samples"],
                subsample=1.0, colsample_bytree=1.0, reg_alpha=0.0,
                reg_lambda=0.0, random_state=args.seed, n_jobs=args.threads,
                deterministic=True, force_col_wise=True, verbosity=-1,
            )
            trial_started = time.perf_counter()
            model.fit(
                x["train"], y["train"],
                eval_set=[(x["validation"], y["validation"])],
                eval_metric="binary_logloss",
                callbacks=[lgb.early_stopping(75), lgb.log_evaluation(50)],
            )
            probabilities = model.predict_proba(
                x["validation"], num_iteration=model.best_iteration_)[:, 1]
            trial = {
                **setting, "learning_rate": 0.05,
                "best_iteration": int(model.best_iteration_),
                "seconds": time.perf_counter() - trial_started,
                "validation": metrics(y["validation"], probabilities),
            }
            joblib.dump(model, model_path)
            trial_path.write_text(json.dumps(trial, indent=2), encoding="utf-8")
        trials.append(trial)
        score = trial["validation"]["log_loss"]
        if best is None or score < best[0]:
            best = (score, model, index, trial)

    model = best[1]
    validation_logits = model.predict(
        x["validation"], raw_score=True, num_iteration=model.best_iteration_)
    temperature = fit_temperature(validation_logits, y["validation"])
    inference_started = time.perf_counter()
    test_logits = model.predict(
        x["test"], raw_score=True, num_iteration=model.best_iteration_)
    inference_seconds = time.perf_counter() - inference_started
    probabilities = sigmoid(test_logits / temperature)
    genbutsu_index = feature_names(args.feature_set).index("genbutsu")
    test_genbutsu = x["test"][:, genbutsu_index] > 0.5
    joblib.dump(model, args.output / "lightgbm.joblib")
    result = {
        "dataset": str(args.data.resolve()), "feature_set": args.feature_set,
        "schema_version": SCHEMAS[args.feature_set], "seed": args.seed,
        "configuration_source": (
            "selected_on_1000_game_screening"
            if args.use_screened_config else "current_run_grid_search"
        ),
        "feature_count": len(feature_names(args.feature_set)),
        "feature_hash": hashlib.sha256(
            "\n".join(feature_names(args.feature_set)).encode()).hexdigest(),
        "rows": {name: len(value.y) for name, value in splits.items()},
        "grid": grid, "trials": trials, "selected_trial": best[2] + 1,
        "selected_config": best[3], "temperature": temperature,
        "test_raw": metrics(y["test"], sigmoid(test_logits)),
        "test_calibrated": metrics(y["test"], probabilities),
        "test_subsets": evaluation_subsets(
            y["test"], probabilities, splits["test"].decision_ids,
            test_genbutsu),
        "safe_selection": safe_selection_rate(
            y["test"], probabilities, splits["test"].decision_ids),
        "inference_seconds": inference_seconds,
        "microseconds_per_candidate": 1e6 * inference_seconds / len(y["test"]),
        "total_seconds": time.perf_counter() - started,
    }
    np.savez_compressed(
        args.output / "test_predictions.npz", row_ids=splits["test"].row_ids,
        decision_ids=splits["test"].decision_ids, labels=y["test"],
        logits=test_logits,
    )
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
