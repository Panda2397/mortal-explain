"""Evaluate the CLI Houou heuristic on a locked extracted test split.

This replays raw MJAI rather than approximating the heuristic from model
features.  In particular, the CLI honor rule needs public-copy counts that are
distinct from copies in the actor's concealed hand.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from evaluator.defend import analyze_defense_candidate
from training.feature_extraction.split import GameRecord, load_events
from training.feature_extraction.state import FullInformationReplay
from training.modeling.evaluate import evaluation_subsets, metrics, sigmoid


def _score_game(game: GameRecord) -> tuple[list[str], list[float], list[bool]]:
    replay = FullInformationReplay()
    row_ids: list[str] = []
    probabilities: list[float] = []
    genbutsu: list[bool] = []
    for event in load_events(game.path):
        decision = replay.apply(event)
        if not decision or not decision["targets"]:
            continue
        for candidate in decision["candidates"]:
            analysis = analyze_defense_candidate(decision["public"], candidate)
            opponents = {item["player_id"]: item for item in analysis["opponents"]}
            for target in decision["targets"]:
                item = opponents[target]
                key = (
                    f"{game.game_hash}:{decision['round_index']}:"
                    f"{decision['event_index']}:{decision['actor']}:"
                    f"{target}:{candidate}"
                )
                row_ids.append(hashlib.sha256(key.encode("utf-8")).hexdigest())
                probabilities.append(
                    item["risk_estimate"]["deal_in_probability"]
                )
                genbutsu.append(item["genbutsu"])
    return row_ids, probabilities, genbutsu


def _manifest(dataset: Path) -> list[GameRecord]:
    table = pq.read_table(dataset / "manifest.parquet").to_pydict()
    root = dataset.resolve()
    records = []
    for index, split in enumerate(table["split"]):
        if split != "test":
            continue
        path = Path(table["path"][index])
        if not path.is_absolute():
            # Manifest paths are preserved relative to the extraction command's
            # working directory (normally mahjong-commentator), not the
            # processed dataset directory.
            candidates = [
                (Path.cwd() / path).resolve(),
                (root / path).resolve(),
                (root.parents[2] / "mahjong-commentator" / path).resolve(),
            ]
            path = next((candidate for candidate in candidates
                         if candidate.exists()), candidates[0])
        if not path.exists():
            raise FileNotFoundError(f"raw game from manifest not found: {path}")
        records.append(GameRecord(
            game_id=table["game_id"][index], path=path,
            game_hash=table["game_hash"][index],
            split_key=table["split_key"][index], split=split,
        ))
    return records


def _paired_bootstrap(
    labels: np.ndarray, baseline: np.ndarray, cat: np.ndarray,
    game_indices: np.ndarray, game_count: int, *, seed: int, samples: int,
) -> dict:
    eps = 1e-7
    baseline = np.clip(baseline, eps, 1 - eps)
    cat = np.clip(cat, eps, 1 - eps)
    base_ll = -(labels * np.log(baseline) + (1 - labels) * np.log(1 - baseline))
    cat_ll = -(labels * np.log(cat) + (1 - labels) * np.log(1 - cat))
    base_br = (baseline - labels) ** 2
    cat_br = (cat - labels) ** 2
    counts = np.bincount(game_indices, minlength=game_count)
    aggregates = {
        "log_loss": np.bincount(game_indices, weights=base_ll - cat_ll,
                                 minlength=game_count),
        "brier": np.bincount(game_indices, weights=base_br - cat_br,
                              minlength=game_count),
    }
    rng = np.random.default_rng(seed)
    draws = {name: np.empty(samples) for name in aggregates}
    for sample in range(samples):
        multiplicity = np.bincount(
            rng.integers(0, game_count, game_count), minlength=game_count)
        denominator = float(np.dot(multiplicity, counts))
        for name, values in aggregates.items():
            draws[name][sample] = np.dot(multiplicity, values) / denominator
    return {
        name: {
            "baseline_minus_cat": float(values.sum() / counts.sum()),
            "paired_game_bootstrap_95_ci": [
                float(np.quantile(draws[name], 0.025)),
                float(np.quantile(draws[name], 0.975)),
            ],
            "interpretation": "positive means CAT-F3C is better",
        }
        for name, values in aggregates.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--cat-artifact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--bootstrap-samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()

    games = _manifest(args.dataset)
    all_ids: list[str] = []
    all_probabilities: list[float] = []
    all_genbutsu: list[bool] = []
    game_indices: list[int] = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        results = executor.map(_score_game, games, chunksize=1)
        for index, (row_ids, probabilities, genbutsu) in enumerate(results, 1):
            all_ids.extend(row_ids)
            all_probabilities.extend(probabilities)
            all_genbutsu.extend(genbutsu)
            game_indices.extend([index - 1] * len(row_ids))
            if index % 100 == 0 or index == len(games):
                print(f"scored {index}/{len(games)} test games", flush=True)

    prediction_file = np.load(args.cat_artifact / "test_predictions.npz")
    expected_ids = prediction_file["row_ids"].astype(str)
    actual_ids = np.asarray(all_ids)
    if not np.array_equal(actual_ids, expected_ids):
        mismatch = np.flatnonzero(actual_ids != expected_ids)
        first = int(mismatch[0]) if len(mismatch) else min(len(actual_ids), len(expected_ids))
        raise ValueError(
            f"locked row alignment failed at {first}: "
            f"replay={len(actual_ids)}, artifact={len(expected_ids)}"
        )
    labels = prediction_file["labels"].astype(np.float64)
    baseline = np.asarray(all_probabilities, dtype=np.float64)
    genbutsu = np.asarray(all_genbutsu, dtype=bool)
    decision_ids = prediction_file["decision_ids"].astype(str)
    cat_results = json.loads(
        (args.cat_artifact / "results.json").read_text(encoding="utf-8"))
    cat = sigmoid(
        prediction_file["logits"] / float(cat_results["temperature"]))

    baseline_metrics = metrics(labels, baseline)
    cat_metrics = metrics(labels, cat)
    result = {
        "baseline": "houou_cheat_sheet_heuristic_v1",
        "comparison_model": "CAT-F3C",
        "dataset": str(args.dataset),
        "test_games": len(games),
        "row_alignment_exact": True,
        "baseline_test": baseline_metrics,
        "baseline_test_subsets": evaluation_subsets(
            labels, baseline, decision_ids, genbutsu),
        "cat_f3c_test": cat_metrics,
        "cat_minus_baseline": {
            name: float(cat_metrics[name] - baseline_metrics[name])
            for name in ("log_loss", "brier", "roc_auc", "pr_auc", "ece_10")
        },
        "relative_error_reduction_percent": {
            name: float(100 * (baseline_metrics[name] - cat_metrics[name]) /
                        baseline_metrics[name])
            for name in ("log_loss", "brier")
        },
        "paired_uncertainty": _paired_bootstrap(
            labels, baseline, cat, np.asarray(game_indices), len(games),
            seed=args.seed, samples=args.bootstrap_samples),
        "bootstrap_samples": args.bootstrap_samples,
        "notes": [
            "Baseline probabilities are the exact uncalibrated CLI output.",
            "CAT probabilities use validation-only temperature calibration.",
            "Confidence intervals resample whole games and preserve row clusters.",
        ],
    }
    args.output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        args.output / "test_predictions.npz", row_ids=actual_ids,
        decision_ids=decision_ids, labels=labels,
        probabilities=baseline, genbutsu=genbutsu,
        game_indices=np.asarray(game_indices, dtype=np.int16),
    )
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
