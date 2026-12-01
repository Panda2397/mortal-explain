"""Read-only viewer for extracted defensive Parquet datasets."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds


DEFAULT_COLUMNS = [
    "row_id",
    "game_id",
    "split",
    "round_index",
    "event_index",
    "actor",
    "target",
    "candidate",
    "actual_discard",
    "candidate_was_actual",
    "turn_number",
    "genbutsu",
    "suji_status",
    "kabe_eliminated_pattern_count",
    "one_chance_affected_pattern_count",
    "candidate_visible_count",
    "label_structural_waits",
    "label_permanent_furiten",
    "label_riichi_furiten",
    "label_can_ron_candidate",
]


def open_parquet(path: str | Path) -> ds.Dataset:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(source)
    if source.is_file() and source.suffix.lower() != ".parquet":
        raise ValueError(f"expected a .parquet file: {source}")
    return ds.dataset(source, format="parquet")


def parse_columns(value: str | None, available: list[str]) -> list[str]:
    if value is None:
        return [name for name in DEFAULT_COLUMNS if name in available]
    if value.strip().lower() == "all":
        return available
    requested = [name.strip() for name in value.split(",") if name.strip()]
    unknown = sorted(set(requested) - set(available))
    if unknown:
        raise ValueError(f"unknown columns: {', '.join(unknown)}")
    return requested


def build_filter(
    dataset: ds.Dataset,
    *,
    split: str | None,
    label: int | None,
    game_id: str | None,
    row_id: str | None,
):
    expression = None

    def add(value):
        nonlocal expression
        expression = value if expression is None else expression & value

    names = set(dataset.schema.names)
    if split is not None:
        if "split" not in names:
            raise ValueError("dataset has no split column")
        add(ds.field("split") == split)
    if label is not None:
        if "label_can_ron_candidate" not in names:
            raise ValueError("dataset has no legal-Ron label column")
        add(ds.field("label_can_ron_candidate") == label)
    if game_id is not None:
        if "game_id" not in names:
            raise ValueError("dataset has no game_id column")
        add(ds.field("game_id") == game_id)
    if row_id is not None:
        if "row_id" not in names:
            raise ValueError("dataset has no row_id column")
        add(ds.field("row_id") == row_id)
    return expression


def take_rows(
    dataset: ds.Dataset,
    *,
    columns: list[str],
    filter_expression,
    limit: int,
) -> list[dict]:
    rows: list[dict] = []
    scanner = dataset.scanner(
        columns=columns,
        filter=filter_expression,
        batch_size=min(max(limit, 1), 1024),
    )
    for batch in scanner.to_batches():
        remaining = limit - len(rows)
        if remaining <= 0:
            break
        rows.extend(batch.slice(0, remaining).to_pylist())
        if len(rows) >= limit:
            break
    return rows


def dataset_summary(dataset: ds.Dataset) -> dict:
    names = set(dataset.schema.names)
    wanted = [
        name for name in (
            "split", "label_can_ron_candidate", "genbutsu",
            "game_id", "row_id",
        )
        if name in names
    ]
    counts = Counter()
    rows = 0
    games = set()
    for batch in dataset.scanner(columns=wanted, batch_size=8192).to_batches():
        values = batch.to_pylist()
        rows += len(values)
        for item in values:
            if "game_id" in item:
                games.add(item["game_id"])
            if "split" in item:
                counts[f"split:{item['split']}"] += 1
            if "label_can_ron_candidate" in item:
                counts[f"label:{item['label_can_ron_candidate']}"] += 1
            if "genbutsu" in item:
                counts[f"genbutsu:{int(item['genbutsu'])}"] += 1
    return {
        "rows": rows,
        "games": len(games) if "game_id" in names else None,
        "columns": len(dataset.schema.names),
        "column_names": dataset.schema.names,
        "counts": dict(sorted(counts.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Parquet file or partition directory")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--columns",
        help="comma-separated columns, or 'all' (default: compact review columns)",
    )
    parser.add_argument(
        "--split", choices=("train", "validation", "test"),
        help="filter when viewing a directory containing multiple splits",
    )
    parser.add_argument("--label", type=int, choices=(0, 1))
    parser.add_argument("--game-id")
    parser.add_argument("--row-id")
    parser.add_argument(
        "--summary", action="store_true",
        help="print dataset counts/schema before rows",
    )
    args = parser.parse_args()
    if args.limit <= 0:
        parser.error("--limit must be positive")

    try:
        dataset = open_parquet(args.path)
        columns = parse_columns(args.columns, dataset.schema.names)
        expression = build_filter(
            dataset,
            split=args.split,
            label=args.label,
            game_id=args.game_id,
            row_id=args.row_id,
        )
        if args.summary:
            print(json.dumps(dataset_summary(dataset), indent=2, sort_keys=True))
        rows = take_rows(
            dataset,
            columns=columns,
            filter_expression=expression,
            limit=args.limit,
        )
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        print(f"\nDisplayed {len(rows)} row(s) from {args.path}", file=sys.stderr)
    except (FileNotFoundError, ValueError, pa.ArrowException) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
