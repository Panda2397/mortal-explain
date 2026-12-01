"""Download complete Houou MJAI games without deriving training features."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from datasets import load_dataset


DEFAULT_DATASET = "hhim8826/tenhou-houou-mjai"


def _safe_name(game_id: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", game_id).strip("._")
    return value or "game"


def save_raw_games(
    output_dir: str | Path,
    *,
    max_games: int | None = None,
    dataset_name: str = DEFAULT_DATASET,
) -> dict:
    """Stream and save one unmodified MJAI JSONL event file per game."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    existing_games = [
        path for path in destination.glob("*.jsonl")
        if path.name != "download_manifest.jsonl"
    ]
    if existing_games:
        raise FileExistsError(
            f"raw output already contains {len(existing_games)} game files: "
            f"{destination}"
        )
    dataset = load_dataset(dataset_name, split="train", streaming=True)
    written = 0
    seen_names: dict[str, int] = {}
    with (destination / "download_manifest.jsonl").open(
        "w", encoding="utf-8"
    ) as manifest:
        for game in dataset:
            if max_games is not None and written >= max_games:
                break
            game_id = str(game["game_id"])
            base = _safe_name(game_id)
            occurrence = seen_names.get(base, 0)
            seen_names[base] = occurrence + 1
            filename = (
                f"{base}.jsonl" if occurrence == 0
                else f"{base}-{occurrence}.jsonl"
            )
            events_text = str(game["events"])
            lines = [line for line in events_text.splitlines() if line.strip()]
            for line in lines:
                json.loads(line)
            (destination / filename).write_text(
                "\n".join(lines) + "\n", encoding="utf-8"
            )
            manifest.write(json.dumps({
                "game_id": game_id,
                "file": filename,
                "event_count": len(lines),
            }, sort_keys=True) + "\n")
            written += 1

    metadata = {
        "dataset": dataset_name,
        "games_written": written,
        "format": "one complete MJAI JSONL event stream per file",
    }
    (destination / "download_metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).with_name("raw"),
    )
    parser.add_argument(
        "--max-games",
        type=int,
        default=10,
        help="number of games to save (default: 10)",
    )
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    args = parser.parse_args()
    if args.max_games is not None and args.max_games <= 0:
        parser.error("--max-games must be positive")
    result = save_raw_games(
        args.output_dir,
        max_games=args.max_games,
        dataset_name=args.dataset,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
