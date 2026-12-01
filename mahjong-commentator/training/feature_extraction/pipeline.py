"""Streaming F1 extraction from persisted complete MJAI games."""

from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from training.feature_extraction import SCHEMA_VERSION
from training.feature_extraction.features import build_f1_row, build_f2_row, build_f2c_row, build_f3c_row
from training.feature_extraction.schema import F1V2_SCHEMA, F2C_SCHEMA, F2_SCHEMA, F3C_SCHEMA, SCHEMA
from training.feature_extraction.split import build_manifest, load_events
from training.feature_extraction.state import FullInformationReplay


def _extract_game(game, feature_set: str = "F1") -> tuple[object, list[dict] | None, dict | None]:
    """Replay one independent game; safe to execute in a worker process."""
    try:
        replay = FullInformationReplay()
        game_rows = []
        for event in load_events(game.path):
            decision = replay.apply(event)
            if not decision or not decision["targets"]:
                continue
            for candidate in decision["candidates"]:
                for target in decision["targets"]:
                    builder = {
                        "F1": build_f1_row,
                        "F1v2": build_f1_row,
                        "F2": build_f2_row,
                        "F2C": build_f2c_row,
                        "F3C": build_f3c_row,
                    }[feature_set]
                    game_rows.append(builder(
                        replay=replay,
                        decision=decision,
                        game_id=game.game_id,
                        game_hash=game.game_hash,
                        split=game.split,
                        candidate=candidate,
                        target=target,
                    ))
        return game, game_rows, None
    except Exception as error:
        return game, None, {
            "game_id": game.game_id,
            "game_hash": game.game_hash,
            "path": str(game.path),
            "split": game.split,
            "error_type": type(error).__name__,
            "reason": str(error),
        }


class PartitionWriter:
    def __init__(self, output_dir: Path, batch_rows: int, schema=SCHEMA) -> None:
        self.output_dir = output_dir
        self.batch_rows = batch_rows
        self.schema = schema
        self.buffers = {name: [] for name in ("train", "validation", "test")}
        self.parts = Counter()
        self.rows = Counter()

    def append(self, split: str, row: dict) -> None:
        self.buffers[split].append(row)
        if len(self.buffers[split]) >= self.batch_rows:
            self.flush(split)

    def flush(self, split: str) -> None:
        rows = self.buffers[split]
        if not rows:
            return
        directory = self.output_dir / split
        directory.mkdir(parents=True, exist_ok=True)
        part = self.parts[split]
        table = pa.Table.from_pylist(rows, schema=self.schema)
        pq.write_table(
            table,
            directory / f"part-{part:05d}.parquet",
            compression="zstd",
        )
        self.rows[split] += len(rows)
        self.parts[split] += 1
        rows.clear()

    def close(self) -> None:
        for split in self.buffers:
            self.flush(split)


def extract_f1_dataset(
    input_dir: str | Path,
    output_dir: str | Path,
    *,
    seed: int = 0,
    batch_rows: int = 10_000,
    progress_every_games: int = 100,
    feature_set: str = "F1",
    workers: int = 1,
) -> dict:
    if batch_rows <= 0:
        raise ValueError("batch_rows must be positive")
    if feature_set not in {"F1", "F1v2", "F2", "F2C", "F3C"}:
        raise ValueError("feature_set must be F1, F1v2, F2, F2C, or F3C")
    if workers <= 0:
        raise ValueError("workers must be positive")
    model_ready = feature_set in {"F1v2", "F2", "F2C", "F3C"}
    schema_version = {
        "F1": SCHEMA_VERSION,
        "F1v2": "f1v2-2.1.0",
        "F2": "f2-3.0.0",
        "F2C": "f2c-3.1.0",
        "F3C": "f3c-4.0.0",
    }[feature_set]
    output_schema = {
        "F1": SCHEMA, "F1v2": F1V2_SCHEMA,
        "F2": F2_SCHEMA, "F2C": F2C_SCHEMA, "F3C": F3C_SCHEMA,
    }[feature_set]
    source = Path(input_dir)
    output = Path(output_dir)
    if any((output / name).exists() for name in (
        "manifest.parquet", "train", "validation", "test"
    )):
        raise FileExistsError(
            f"output already contains an extraction: {output}"
        )
    output.mkdir(parents=True, exist_ok=True)

    manifest, duplicates = build_manifest(source, seed=seed)
    manifest_rows = [
        {
            "game_id": item.game_id,
            "path": str(item.path),
            "game_hash": item.game_hash,
            "split_key": item.split_key,
            "split": item.split,
            "split_seed": seed,
            "schema_version": schema_version,
        }
        for item in manifest
    ]
    if manifest_rows:
        pq.write_table(
            pa.Table.from_pylist(manifest_rows),
            output / "manifest.parquet",
            compression="zstd",
        )
    (output / "duplicates.json").write_text(
        json.dumps(duplicates, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    writer = PartitionWriter(output, batch_rows, output_schema)
    invalid = []
    game_counts = Counter()
    label_counts = Counter()
    if workers == 1:
        results = (_extract_game(game, feature_set) for game in manifest)
    else:
        executor = ProcessPoolExecutor(max_workers=workers)
        results = executor.map(
            _extract_game, manifest, [feature_set] * len(manifest), chunksize=1
        )
    try:
        for number, (game, game_rows, error) in enumerate(results, 1):
            if error is not None:
                invalid.append(error)
                continue
            for row in game_rows:
                if model_ready and not row["label_reliable"]:
                    continue
                if model_ready:
                    row["schema_version"] = schema_version
                writer.append(game.split, row)
                label_counts[
                    f"{game.split}:{row['label_can_ron_candidate']}"
                ] += 1
            game_counts[game.split] += 1
            if progress_every_games and number % progress_every_games == 0:
                print(f"processed {number}/{len(manifest)} games", flush=True)
    finally:
        if workers != 1:
            executor.shutdown()
    writer.close()

    with (output / "invalid_games.jsonl").open("w", encoding="utf-8") as target:
        for item in invalid:
            target.write(json.dumps(item, sort_keys=True) + "\n")

    summary = {
        "schema_version": schema_version,
        "split_seed": seed,
        "unique_games": len(manifest),
        "duplicate_games": len(duplicates),
        "valid_games_by_split": dict(game_counts),
        "invalid_games": len(invalid),
        "rows_by_split": dict(writer.rows),
        "labels_by_split_and_value": dict(label_counts),
        "target_filter": "accepted_riichi",
        "feature_set": feature_set,
        "model_ready": model_ready,
    }
    (output / "extraction_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary
