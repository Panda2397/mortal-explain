"""Train and evaluate T1/T2 tenpai baselines, LR, and LightGBM."""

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
import pyarrow.dataset as ds
from sklearn.linear_model import LogisticRegression

from evaluator.defend import _interpolated_open_tenpai
from training.modeling.evaluate import fit_temperature, metrics, sigmoid


SCHEMA_VERSIONS = {"T1": "tenpai-t1-1.0.0", "T2": "tenpai-t2-2.0.0",
                   "T3": "tenpai-t3-3.0.0"}
T2_DISCARD_SLOTS = 21
NUMERIC = (
    "turn_number", "global_discard_number", "target_discard_count",
    "target_open_meld_count", "target_nominal_concealed_count",
    "target_chi_count", "target_pon_count", "target_daiminkan_count",
    "target_ankan_count", "target_kakan_count", "target_tedashi_count",
    "target_tsumogiri_count", "target_recent_terminal_honor_count",
    "target_recent_tsumogiri_count", "target_recent_repeated_type_count",
    "target_consecutive_tsumogiri_run", "dora_indicator_count",
    "target_is_dealer", "other_riichi_count",
)
VECTORS = (
    "target_tedashi_counts", "target_tsumogiri_counts",
    "target_recent_suit_counts", "visible_counts", "dora_tile_counts",
)
WINDS = ("E", "S", "W", "N")
T3_NUMERIC = (
    "actor_placement", "target_placement", "actor_score_tied",
    "target_score_tied", "target_minus_actor_score", "actor_gap_above",
    "actor_gap_above_missing", "actor_gap_below", "actor_gap_below_missing",
    "target_gap_above", "target_gap_above_missing", "target_gap_below",
    "target_gap_below_missing", "actor_is_dealer", "kyoku", "honba", "kyotaku",
)
COLUMNS = (*NUMERIC, *VECTORS, "round_wind", "target_seat_wind",
           "label_structural_tenpai", "row_id")


def feature_names(feature_set="T1") -> list[str]:
    names = list(NUMERIC)
    for name, width in zip(VECTORS, (34, 34, 4, 34, 34)):
        names.extend(f"{name}[{i}]" for i in range(width))
    names.extend(f"round_wind={w}" for w in WINDS)
    names.extend(f"target_seat_wind={w}" for w in WINDS)
    if feature_set in {"T2", "T3"}:
        names.extend(f"target_discard_present[{i}]" for i in range(T2_DISCARD_SLOTS))
        names.extend(
            f"target_discard_tile[{slot}]={tile}"
            for slot in range(T2_DISCARD_SLOTS) for tile in range(34)
        )
        names.extend(f"target_discard_tsumogiri[{i}]" for i in range(T2_DISCARD_SLOTS))
    if feature_set == "T3":
        names.extend(f"scores_actor_relative[{i}]" for i in range(4))
        names.extend(T3_NUMERIC)
    return names


def _one_hot(values) -> np.ndarray:
    mapping = {value: index for index, value in enumerate(WINDS)}
    result = np.zeros((len(values), 4), dtype=np.float32)
    for row, value in enumerate(values):
        result[row, mapping[value]] = 1
    return result


def input_columns(feature_set="T1") -> list[str]:
    columns = list(COLUMNS)
    if feature_set in {"T2", "T3"}:
        columns.extend(("target_discard_present", "target_discard_tile_indices",
                        "target_discard_tsumogiri"))
    if feature_set == "T3":
        columns.extend(("scores_actor_relative", *T3_NUMERIC))
    return columns


def encode_pydict(data: dict, feature_set="T1") -> np.ndarray:
    blocks = [np.column_stack([data[name] for name in NUMERIC]).astype(np.float32)]
    blocks.extend(np.asarray(data[name], dtype=np.float32) for name in VECTORS)
    blocks.extend((_one_hot(data["round_wind"]),
                   _one_hot(data["target_seat_wind"])))
    if feature_set in {"T2", "T3"}:
        present = np.asarray(data["target_discard_present"], dtype=np.float32)
        indices = np.asarray(data["target_discard_tile_indices"], dtype=np.int8)
        tile_one_hot = np.zeros(
            (len(indices), T2_DISCARD_SLOTS, 34), dtype=np.float32)
        rows = np.arange(len(indices))[:, None]
        slots = np.arange(T2_DISCARD_SLOTS)[None, :]
        tile_one_hot[rows, slots, indices] = present
        blocks.extend((present, tile_one_hot.reshape(len(indices), -1),
                       np.asarray(data["target_discard_tsumogiri"],
                                  dtype=np.float32) * present))
    if feature_set == "T3":
        blocks.append(np.asarray(data["scores_actor_relative"], dtype=np.float32))
        blocks.append(np.column_stack([data[name] for name in T3_NUMERIC]).astype(np.float32))
    return np.column_stack(blocks)


def load_split(path: Path, feature_set="T1") -> dict:
    table = ds.dataset(path, format="parquet").to_table(
        columns=input_columns(feature_set))
    data = table.to_pydict()
    return {
        "x": encode_pydict(data, feature_set),
        "y": np.asarray(data["label_structural_tenpai"], dtype=np.float32),
        "row_ids": np.asarray(data["row_id"], dtype="S64"),
        "turn": np.asarray(data["turn_number"], dtype=np.int16),
        "calls": np.asarray(data["target_open_meld_count"], dtype=np.int8),
    }


def standardized(data: dict) -> tuple[dict, np.ndarray, np.ndarray]:
    mean = data["train"]["x"].mean(axis=0, dtype=np.float64)
    std = data["train"]["x"].std(axis=0, dtype=np.float64)
    std[std < 1e-7] = 1.0
    return ({split: ((values["x"] - mean) / std).astype(np.float32)
             for split, values in data.items()}, mean, std)


def calibrated_result(validation_logits, test_logits, validation_y, test_y):
    temperature = fit_temperature(validation_logits, validation_y)
    return temperature, metrics(test_y, sigmoid(test_logits / temperature))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--threads", type=int, default=-1)
    parser.add_argument("--feature-set", choices=("T1", "T2", "T3"), default="T1")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    data = {split: load_split(args.data / split, args.feature_set)
            for split in ("train", "validation", "test")}
    names = feature_names(args.feature_set)
    if any(values["x"].shape[1] != len(names) for values in data.values()):
        raise ValueError(f"{args.feature_set} feature width mismatch")

    train_rate = float(data["train"]["y"].mean())
    constant = {
        split: np.full(len(values["y"]), train_rate, dtype=np.float64)
        for split, values in data.items()
    }
    houou = {split: np.asarray([
        _interpolated_open_tenpai(turn, calls)
        for turn, calls in zip(values["turn"], values["calls"])
    ]) for split, values in data.items()}

    scaled, mean, std = standardized(data)
    lr_trials = []
    selected_lr = None
    for c in (0.1, 1.0, 10.0):
        model = LogisticRegression(
            C=c, solver="saga", max_iter=300, tol=1e-4,
            random_state=args.seed, n_jobs=args.threads,
        )
        trial_started = time.perf_counter()
        model.fit(scaled["train"], data["train"]["y"])
        validation_logits = model.decision_function(scaled["validation"])
        temperature = fit_temperature(validation_logits, data["validation"]["y"])
        validation = metrics(
            data["validation"]["y"], sigmoid(validation_logits / temperature))
        trial = {"C": c, "temperature": temperature,
                 "validation": validation,
                 "seconds": time.perf_counter() - trial_started}
        lr_trials.append(trial)
        if selected_lr is None or validation["log_loss"] < selected_lr[0]:
            selected_lr = (validation["log_loss"], model, trial)
        print(f"LR C={c}: validation log loss={validation['log_loss']:.6f}", flush=True)

    lr_model = selected_lr[1]
    lr_trial = selected_lr[2]
    lr_test_logits = lr_model.decision_function(scaled["test"])
    lr_test_probability = sigmoid(lr_test_logits / lr_trial["temperature"])
    # The tree uses raw inputs. Release the second full dense copy before
    # LightGBM so wide T2/T3 runs do not cross the machine's memory boundary.
    del scaled

    lgb_model = lgb.LGBMClassifier(
        objective="binary", n_estimators=2000, learning_rate=0.03,
        num_leaves=15, min_child_samples=200, subsample=1.0,
        colsample_bytree=1.0, random_state=args.seed, n_jobs=args.threads,
    )
    lgb_started = time.perf_counter()
    lgb_model.fit(
        data["train"]["x"], data["train"]["y"],
        eval_set=[(data["validation"]["x"], data["validation"]["y"])],
        callbacks=[lgb.early_stopping(75), lgb.log_evaluation(100)],
    )
    # LightGBM has consumed the training matrix. Keeping it during validation
    # and test prediction needlessly retains several GB for wide T3 inputs.
    data["train"]["x"] = None
    lgb_validation_logits = lgb_model.predict(
        data["validation"]["x"], raw_score=True)
    lgb_temperature = fit_temperature(
        lgb_validation_logits, data["validation"]["y"])
    lgb_test_logits = lgb_model.predict(data["test"]["x"], raw_score=True)
    lgb_test_probability = sigmoid(lgb_test_logits / lgb_temperature)

    result = {
        "schema_version": SCHEMA_VERSIONS[args.feature_set],
        "feature_set": args.feature_set,
        "seed": args.seed, "feature_count": len(names),
        "feature_hash": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "rows": {split: len(values["y"]) for split, values in data.items()},
        "training_prevalence": train_rate,
        "baselines": {
            "empirical_historical_constant": {
                "definition": "training positive rows / training rows",
                "validation": metrics(data["validation"]["y"], constant["validation"]),
                "test": metrics(data["test"]["y"], constant["test"]),
            },
            "houou_turn_call_heuristic": {
                "definition": "_interpolated_open_tenpai(turn, open_meld_count)",
                "validation": metrics(data["validation"]["y"], houou["validation"]),
                "test": metrics(data["test"]["y"], houou["test"]),
            },
        },
        "logistic_regression": {
            "trials": lr_trials, "selected_C": lr_trial["C"],
            "temperature": lr_trial["temperature"],
            "test": metrics(data["test"]["y"], lr_test_probability),
        },
        "lightgbm": {
            "configuration": {"num_leaves": 15, "min_child_samples": 200,
                              "learning_rate": 0.03},
            "best_iteration": lgb_model.best_iteration_,
            "temperature": lgb_temperature,
            "validation": metrics(
                data["validation"]["y"],
                sigmoid(lgb_validation_logits / lgb_temperature)),
            "test": metrics(data["test"]["y"], lgb_test_probability),
            "seconds": time.perf_counter() - lgb_started,
        },
        "catboost_status": (
            "not_run: CatBoost is unavailable in the active Python 3.14 venv; "
            "LightGBM provides the predeclared boosted-tree comparison"
        ),
        "total_seconds": time.perf_counter() - started,
    }
    joblib.dump(lr_model, args.output / "logistic_regression.joblib")
    joblib.dump(lgb_model, args.output / "lightgbm.joblib")
    np.savez_compressed(args.output / "preprocessing.npz", mean=mean, std=std,
                        feature_names=np.asarray(names))
    np.savez_compressed(
        args.output / "test_predictions.npz",
        row_ids=data["test"]["row_ids"], labels=data["test"]["y"],
        constant=constant["test"], houou=houou["test"],
        logistic=lr_test_probability, lightgbm=lgb_test_probability,
    )
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
