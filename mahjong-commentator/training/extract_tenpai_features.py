"""Extract T1 non-Riichi opponent tenpai rows from raw MJAI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training.tenpai_extraction.pipeline import extract_t1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--batch-rows", type=int, default=10_000)
    parser.add_argument("--progress-every-games", type=int, default=100)
    parser.add_argument("--feature-set", choices=("T1", "T2", "T3"), default="T1")
    args = parser.parse_args()
    print(json.dumps(extract_t1(
        args.input, args.output, seed=args.seed, workers=args.workers,
        batch_rows=args.batch_rows,
        progress_every_games=args.progress_every_games, feature_set=args.feature_set,
    ), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
