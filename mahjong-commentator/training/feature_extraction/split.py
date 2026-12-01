"""Deterministic complete-game deduplication and split manifests."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GameRecord:
    game_id: str
    path: Path
    game_hash: str
    split_key: str
    split: str


def load_events(path: str | Path) -> list[dict]:
    events = []
    with Path(path).open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if line.strip():
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"{path}:{line_number} is not an event object")
                events.append(value)
    if not events:
        raise ValueError(f"{path} contains no MJAI events")
    return events


def canonical_hash(events: list[dict]) -> str:
    digest = hashlib.sha256()
    for event in events:
        digest.update(json.dumps(
            event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def build_manifest(
    input_dir: str | Path,
    *,
    seed: int,
    train_ratio: float = 0.70,
    validation_ratio: float = 0.15,
) -> tuple[list[GameRecord], list[dict]]:
    directory = Path(input_dir)
    source_ids = {}
    download_manifest = directory / "download_manifest.jsonl"
    if download_manifest.exists():
        with download_manifest.open("r", encoding="utf-8") as source:
            for line in source:
                if line.strip():
                    item = json.loads(line)
                    source_ids[str(Path(item["file"]))] = str(item["game_id"])
    paths = sorted(
        path for path in directory.rglob("*.jsonl")
        if path.is_file() and path.name != "download_manifest.jsonl"
    )
    unique: dict[str, tuple[str, Path]] = {}
    duplicates = []
    for path in paths:
        events = load_events(path)
        game_hash = canonical_hash(events)
        relative = str(path.relative_to(directory))
        game_id = source_ids.get(relative, path.stem)
        if game_hash in unique:
            kept_id, kept_path = unique[game_hash]
            duplicates.append({
                "duplicate_game_id": game_id,
                "duplicate_path": str(path),
                "kept_game_id": kept_id,
                "kept_path": str(kept_path),
                "game_hash": game_hash,
            })
            continue
        unique[game_hash] = (game_id, path)

    ranked = []
    for game_hash, (game_id, path) in unique.items():
        split_key = hashlib.sha256(f"{seed}:{game_hash}".encode("ascii")).hexdigest()
        ranked.append((split_key, game_hash, game_id, path))
    ranked.sort()

    count = len(ranked)
    train_end = math.floor(train_ratio * count)
    validation_end = train_end + math.floor(validation_ratio * count)
    records = []
    for index, (split_key, game_hash, game_id, path) in enumerate(ranked):
        split = (
            "train" if index < train_end
            else "validation" if index < validation_end
            else "test"
        )
        records.append(GameRecord(
            game_id=game_id,
            path=path,
            game_hash=game_hash,
            split_key=split_key,
            split=split,
        ))
    return records, duplicates
