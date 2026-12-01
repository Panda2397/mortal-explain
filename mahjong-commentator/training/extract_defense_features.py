"""Extract F1 accepted-Riichi defensive samples from raw MJAI files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training.feature_extraction.pipeline import extract_f1_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--batch-rows", type=int, default=10_000)
    parser.add_argument("--progress-every-games", type=int, default=100)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument(
        "--feature-set",
        choices=("F1", "F1v2", "F2", "F2C", "F3C"),
        default="F1",
        help=("F1 keeps the audit schema; F1v2 writes strict basic inputs; "
              "F2 writes wide behavior; F2C compact behavior; F3C adds strategy"),
    )
    args = parser.parse_args()
    summary = extract_f1_dataset(
        args.input,
        args.output,
        seed=args.seed,
        batch_rows=args.batch_rows,
        progress_every_games=args.progress_every_games,
        feature_set=args.feature_set,
        workers=args.workers,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
