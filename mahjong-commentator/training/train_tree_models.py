"""Train XGBoost, CatBoost, or Random Forest on cached defense matrices."""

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
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from training.modeling.evaluate import (
    evaluation_subsets, fit_temperature, metrics, safe_selection_rate, sigmoid,
)


SCHEMAS = {"F1": "f1v2-2.1.0", "F2C": "f2c-3.1.0", "F3C": "f3c-4.0.0"}


def load_cache(root: Path) -> dict:
    result = {}
    for split in ("train", "validation", "test"):
        path = root / split
        result[split] = {
            "x": np.load(path / "x.npy", mmap_mode="r"),
            "y": np.load(path / "y.npy", mmap_mode="r"),
            "decision_ids": (
                np.load(path / "decision_ids.npy", mmap_mode="r")
                if split == "test" else None
            ),
            "row_ids": (
                np.load(path / "row_ids.npy", mmap_mode="r")
                if split == "test" else None
            ),
        }
    return result


def grid(family: str) -> list[dict]:
    if family == "xgboost":
        return [
            {"max_depth": depth, "min_child_weight": child}
            for depth in (4, 6) for child in (5, 20)
        ]
    if family == "catboost":
        return [
            {"depth": depth, "l2_leaf_reg": regularization}
            for depth in (5, 7) for regularization in (3.0, 10.0)
        ]
    return [
        {"max_depth": depth, "min_samples_leaf": leaf}
        for depth in (12, 20) for leaf in (20, 100)
    ]


def build_model(family: str, setting: dict, seed: int, threads: int):
    if family == "xgboost":
        from xgboost import XGBClassifier
        return XGBClassifier(
            objective="binary:logistic", eval_metric="logloss",
            n_estimators=2000, learning_rate=0.05, tree_method="hist",
            max_depth=setting["max_depth"],
            min_child_weight=setting["min_child_weight"],
            subsample=1.0, colsample_bytree=1.0, reg_alpha=0.0, reg_lambda=1.0,
            early_stopping_rounds=75, random_state=seed, n_jobs=threads,
        )
    if family == "catboost":
        from catboost import CatBoostClassifier
        return CatBoostClassifier(
            loss_function="Logloss", eval_metric="Logloss", iterations=2000,
            learning_rate=0.05, depth=setting["depth"],
            l2_leaf_reg=setting["l2_leaf_reg"], random_seed=seed,
            thread_count=threads, od_type="Iter", od_wait=75,
            allow_writing_files=False, verbose=100,
        )
    return RandomForestClassifier(
        n_estimators=200, criterion="log_loss", max_depth=setting["max_depth"],
        min_samples_leaf=setting["min_samples_leaf"], max_features="sqrt",
        bootstrap=True, random_state=seed, n_jobs=threads, verbose=0,
    )


def fit_model(family: str, model, data: dict) -> None:
    if family == "xgboost":
        model.fit(
            data["train"]["x"], data["train"]["y"],
            eval_set=[(data["validation"]["x"], data["validation"]["y"])],
            verbose=100,
        )
    elif family == "catboost":
        model.fit(
            data["train"]["x"], data["train"]["y"],
            eval_set=(data["validation"]["x"], data["validation"]["y"]),
            use_best_model=True,
        )
    else:
        model.fit(data["train"]["x"], data["train"]["y"])


def probabilities(model, x) -> np.ndarray:
    return model.predict_proba(x)[:, 1]


def raw_scores(family: str, model, x) -> np.ndarray:
    if family == "xgboost":
        from xgboost import DMatrix
        limit = (0, model.best_iteration + 1)
        return model.get_booster().predict(
            DMatrix(x), output_margin=True, iteration_range=limit)
    if family == "catboost":
        return np.asarray(model.predict(x, prediction_type="RawFormulaVal"))
    probability = np.clip(probabilities(model, x), 1e-7, 1 - 1e-7)
    return np.log(probability / (1.0 - probability))


def best_iteration(family: str, model) -> int | None:
    if family == "xgboost":
        return int(model.best_iteration + 1)
    if family == "catboost":
        return int(model.get_best_iteration() + 1)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("xgboost", "catboost", "random_forest"), required=True)
    parser.add_argument("--feature-set", choices=tuple(SCHEMAS), required=True)
    parser.add_argument("--encoded-cache", required=True, type=Path)
    parser.add_argument("--preprocessing", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--threads", type=int, default=-1)
    parser.add_argument(
        "--use-screened-config", action="store_true",
        help=("Use the family configuration selected by the 1,000-game "
              "screening study; validation still controls early stopping."),
    )
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    checkpoints = args.output / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    identity = {
        "family": args.family, "feature_set": args.feature_set,
        "encoded_cache": str(args.encoded_cache.resolve()), "seed": args.seed,
        "use_screened_config": args.use_screened_config,
    }
    identity_path = args.output / "run_identity.json"
    if identity_path.exists() and json.loads(identity_path.read_text()) != identity:
        parser.error("existing output belongs to a different run configuration")
    identity_path.write_text(json.dumps(identity, indent=2), encoding="utf-8")

    started = time.perf_counter()
    data = load_cache(args.encoded_cache)
    feature_metadata = json.loads(args.preprocessing.read_text(encoding="utf-8"))
    names = feature_metadata["feature_names"]
    if len(names) != data["train"]["x"].shape[1]:
        parser.error("preprocessing feature names do not match encoded matrix")
    print("loaded " + ", ".join(
        f"{split}={len(values['y'])}" for split, values in data.items()), flush=True)

    trials, selected = [], None
    screened = {
        "xgboost": {"max_depth": 4, "min_child_weight": 20},
        "catboost": {"depth": 7, "l2_leaf_reg": 3.0},
        "random_forest": {"max_depth": 20, "min_samples_leaf": 20},
    }
    settings = [screened[args.family]] if args.use_screened_config else grid(args.family)
    for index, setting in enumerate(settings):
        model_path = checkpoints / f"{args.family}_{index:02d}.joblib"
        trial_path = checkpoints / f"{args.family}_{index:02d}.json"
        if model_path.exists() and trial_path.exists():
            model = joblib.load(model_path)
            trial = json.loads(trial_path.read_text(encoding="utf-8"))
            print(f"resumed {args.family} {index + 1}/{len(settings)}", flush=True)
        else:
            print(f"training {args.family} {index + 1}/{len(settings)}: {setting}", flush=True)
            model = build_model(args.family, setting, args.seed, args.threads)
            trial_started = time.perf_counter()
            fit_model(args.family, model, data)
            validation_probability = probabilities(model, data["validation"]["x"])
            trial = {
                **setting, "best_iteration": best_iteration(args.family, model),
                "seconds": time.perf_counter() - trial_started,
                "validation": metrics(data["validation"]["y"], validation_probability),
            }
            joblib.dump(model, model_path)
            trial_path.write_text(json.dumps(trial, indent=2), encoding="utf-8")
        trials.append(trial)
        score = trial["validation"]["log_loss"]
        if selected is None or score < selected[0]:
            selected = (score, model, index, trial)

    model = selected[1]
    validation_logits = raw_scores(args.family, model, data["validation"]["x"])
    temperature = fit_temperature(validation_logits, data["validation"]["y"])
    inference_started = time.perf_counter()
    test_logits = raw_scores(args.family, model, data["test"]["x"])
    inference_seconds = time.perf_counter() - inference_started
    test_probability = sigmoid(test_logits / temperature)
    genbutsu = data["test"]["x"][:, names.index("genbutsu")] > 0.5
    decision_ids = data["test"]["decision_ids"]
    result = {
        "family": args.family, "feature_set": args.feature_set,
        "schema_version": SCHEMAS[args.feature_set], "seed": args.seed,
        "configuration_source": (
            "selected_on_1000_game_screening"
            if args.use_screened_config else "current_run_grid_search"
        ),
        "feature_count": len(names),
        "feature_hash": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "rows": {split: len(values["y"]) for split, values in data.items()},
        "grid": settings, "trials": trials, "selected_trial": selected[2] + 1,
        "selected_config": selected[3], "temperature": temperature,
        "test_raw": metrics(data["test"]["y"], sigmoid(test_logits)),
        "test_calibrated": metrics(data["test"]["y"], test_probability),
        "test_subsets": evaluation_subsets(
            data["test"]["y"], test_probability, decision_ids, genbutsu),
        "safe_selection": safe_selection_rate(
            data["test"]["y"], test_probability, decision_ids),
        "inference_seconds": inference_seconds,
        "microseconds_per_candidate": 1e6 * inference_seconds / len(test_probability),
        "total_seconds": time.perf_counter() - started,
    }
    joblib.dump(model, args.output / f"{args.family}.joblib")
    np.savez_compressed(
        args.output / "test_predictions.npz", row_ids=data["test"]["row_ids"],
        decision_ids=decision_ids, labels=data["test"]["y"], logits=test_logits,
    )
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "family": args.family, "feature_set": args.feature_set,
        "selected_trial": result["selected_trial"],
        "selected_config": result["selected_config"],
        "test_calibrated": result["test_calibrated"],
        "safe_selection": result["safe_selection"],
        "microseconds_per_candidate": result["microseconds_per_candidate"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
