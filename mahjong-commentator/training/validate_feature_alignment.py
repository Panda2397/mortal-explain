"""Verify that feature datasets contain identical ordered examples and labels."""

from __future__ import annotations

import argparse
from itertools import zip_longest
from pathlib import Path

import pyarrow.dataset as ds


COLUMNS = ("row_id", "decision_id", "label_can_ron_candidate")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets", nargs="+", type=Path)
    parser.add_argument("--batch-size", type=int, default=65_536)
    args = parser.parse_args()
    if len(args.datasets) < 2:
        parser.error("provide at least two dataset roots")

    for split in ("train", "validation", "test"):
        streams = [
            ds.dataset(root / split, format="parquet").scanner(
                columns=list(COLUMNS), batch_size=args.batch_size).to_batches()
            for root in args.datasets
        ]
        rows = 0
        for batches in zip_longest(*streams):
            if any(batch is None for batch in batches):
                raise ValueError(f"batch count differs in {split} after row {rows}")
            reference = batches[0]
            if any(not reference.equals(batch) for batch in batches[1:]):
                raise ValueError(f"ordered rows differ in {split} at row {rows}")
            rows += reference.num_rows
        print(f"{split}: aligned {rows:,} rows", flush=True)


if __name__ == "__main__":
    main()
