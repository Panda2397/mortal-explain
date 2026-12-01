"""Streaming T1 extraction from full-information games."""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from training.feature_extraction.pipeline import PartitionWriter
from training.feature_extraction.split import build_manifest, load_events
from training.feature_extraction.state import FullInformationReplay
from training.tenpai_extraction import SCHEMA_VERSION, T2_SCHEMA_VERSION, T3_SCHEMA_VERSION
from training.tenpai_extraction.features import build_t1_row, build_t2_row, build_t3_row
from training.tenpai_extraction.labels import structural_tenpai_label
from training.tenpai_extraction.schema import T1_SCHEMA, T2_SCHEMA, T3_SCHEMA


def _extract_game(game, feature_set="T1"):
    try:
        replay = FullInformationReplay()
        rows = []
        for event in load_events(game.path):
            decision = replay.apply(event)
            if not decision:
                continue
            for target in range(4):
                if target == decision["actor"]:
                    continue
                state = decision["public"]["riichi_by_player"][target]
                if state["declared"] or state["accepted"]:
                    continue
                builder = {"T1": build_t1_row, "T2": build_t2_row,
                           "T3": build_t3_row}[feature_set]
                rows.append(builder(
                    replay=replay, decision=decision, game=game, target=target,
                    label=structural_tenpai_label(replay, target),
                ))
        return game, rows, None
    except Exception as error:
        return game, None, {
            "game_id": game.game_id, "path": str(game.path),
            "error_type": type(error).__name__, "reason": str(error),
        }


def extract_t1(input_dir, output_dir, *, seed=17, workers=1,
               batch_rows=10_000, progress_every_games=100, feature_set="T1"):
    if feature_set not in {"T1", "T2", "T3"}:
        raise ValueError("feature_set must be T1, T2, or T3")
    schema_version = {"T1": SCHEMA_VERSION, "T2": T2_SCHEMA_VERSION,
                      "T3": T3_SCHEMA_VERSION}[feature_set]
    output_schema = {"T1": T1_SCHEMA, "T2": T2_SCHEMA,
                     "T3": T3_SCHEMA}[feature_set]
    output = Path(output_dir)
    if any((output / name).exists() for name in
           ("manifest.parquet", "train", "validation", "test")):
        raise FileExistsError(f"output already contains extraction: {output}")
    output.mkdir(parents=True, exist_ok=True)
    manifest, duplicates = build_manifest(input_dir, seed=seed)
    pq.write_table(pa.Table.from_pylist([{
        "game_id": g.game_id, "path": str(g.path), "game_hash": g.game_hash,
        "split_key": g.split_key, "split": g.split, "split_seed": seed,
        "schema_version": schema_version,
    } for g in manifest]), output / "manifest.parquet", compression="zstd")
    (output / "duplicates.json").write_text(
        json.dumps(duplicates, indent=2) + "\n", encoding="utf-8")
    writer = PartitionWriter(output, batch_rows, output_schema)
    games = Counter(); labels = Counter(); invalid = []
    executor = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    results = (executor.map(_extract_game, manifest,
                            [feature_set] * len(manifest), chunksize=1)
               if executor else (_extract_game(game, feature_set) for game in manifest))
    try:
        for number, (game, rows, error) in enumerate(results, 1):
            if error:
                invalid.append(error)
            else:
                games[game.split] += 1
                for row in rows:
                    writer.append(game.split, row)
                    labels[f"{game.split}:{row['label_structural_tenpai']}"] += 1
            if progress_every_games and number % progress_every_games == 0:
                print(f"processed {number}/{len(manifest)} games", flush=True)
    finally:
        if executor:
            executor.shutdown()
        writer.close()
    with (output / "invalid_games.jsonl").open("w", encoding="utf-8") as f:
        for item in invalid:
            f.write(json.dumps(item, sort_keys=True) + "\n")
    summary = {
        "schema_version": schema_version, "feature_set": feature_set,
        "split_seed": seed, "unique_games": len(manifest),
        "duplicate_games": len(duplicates), "valid_games_by_split": dict(games),
        "invalid_games": len(invalid), "rows_by_split": dict(writer.rows),
        "labels_by_split_and_value": dict(labels),
        "sample_unit": "pre_discard_decision_non_riichi_target",
        "riichi_policy": "excluded_from_learned_rows_inference_override_1.0",
    }
    (output / "extraction_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary
