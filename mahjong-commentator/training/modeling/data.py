"""Leakage-safe fixed F1v2 encoding and Parquet loading."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow.dataset as ds


RANKS = tuple(range(10))
SUITS = ("m", "p", "s", "honor")
WINDS = ("E", "S", "W", "N", None)
SUJI = ("not_applicable", "none", "partial", "full")
BOOL_COLUMNS = (
    "candidate_is_terminal", "candidate_is_honor", "candidate_is_yakuhai",
    "candidate_dora_proximity_1", "candidate_dora_proximity_2",
    "target_is_dealer", "genbutsu",
)
NUMERIC_COLUMNS = (
    "turn_number", "riichi_opponent_count", "candidate_visible_count",
    "candidate_dora_count", "suji_eliminated_ryanmen_count",
    "remaining_live_suji_count", "kabe_eliminated_pattern_count",
    "one_chance_affected_pattern_count",
)
VECTOR_COLUMNS = (("visible_counts", 34), ("dora_tile_counts", 34))
MODEL_COLUMNS = (
    "candidate_rank", "candidate_suit", *BOOL_COLUMNS, *NUMERIC_COLUMNS,
    "visible_counts", "dora_tile_counts", "round_wind", "suji_status",
    "suji_lower_safe", "suji_upper_safe", "suji_line_safe",
    "label_can_ron_candidate",
)
F2_COLUMNS = (
    "target_discard_present", "target_discard_tile_indices",
    "target_discard_tsumogiri", "target_discard_is_riichi",
    "target_discard_count", "target_discards_since_riichi",
)
F2C_COLUMNS = (
    "target_tedashi_counts", "target_tsumogiri_counts",
    "target_riichi_declaration_tile_index", "target_discard_count",
    "target_pre_riichi_discard_count", "target_discards_since_riichi",
    "target_recent_suit_counts", "target_recent_terminal_honor_count",
    "target_recent_tsumogiri_count", "target_recent_repeated_type_count",
    "target_consecutive_tsumogiri_run",
)
F3C_COLUMNS = (
    "scores_actor_relative", "actor_placement", "target_placement",
    "actor_score_tied", "target_score_tied", "target_minus_actor_score",
    "actor_gap_above", "actor_gap_above_missing", "actor_gap_below",
    "actor_gap_below_missing", "target_gap_above",
    "target_gap_above_missing", "target_gap_below",
    "target_gap_below_missing", "actor_is_dealer", "kyoku", "honba",
    "kyotaku",
)
PLACEMENTS = (1, 2, 3, 4)
KYOKU = (1, 2, 3, 4)


def feature_names(feature_set: str = "F1") -> list[str]:
    if feature_set not in {"F1", "F2", "F2C", "F3C"}:
        raise ValueError("feature_set must be F1, F2, F2C, or F3C")
    names = [f"candidate_rank={value}" for value in RANKS]
    names += [f"candidate_suit={value}" for value in SUITS]
    names += list(BOOL_COLUMNS)
    names += list(NUMERIC_COLUMNS)
    for name, width in VECTOR_COLUMNS:
        names += [f"{name}[{index}]" for index in range(width)]
    names += [f"round_wind={value or 'missing'}" for value in WINDS]
    names += [f"suji_status={value}" for value in SUJI]
    for name in ("suji_lower_safe", "suji_upper_safe"):
        names += [name, f"{name}_applicable"]
    names += [f"suji_line_safe[{index}]" for index in range(18)]
    if feature_set == "F2":
        names += [f"target_discard_present[{index}]" for index in range(20)]
        names += [
            f"target_discard_tile[{slot}]={tile}"
            for slot in range(20) for tile in range(34)
        ]
        names += [f"target_discard_tsumogiri[{index}]" for index in range(20)]
        names += [f"target_discard_is_riichi[{index}]" for index in range(20)]
        names += ["target_discard_count", "target_discards_since_riichi"]
    elif feature_set in {"F2C", "F3C"}:
        names += [f"target_tedashi_counts[{index}]" for index in range(34)]
        names += [f"target_tsumogiri_counts[{index}]" for index in range(34)]
        names += [
            f"target_riichi_declaration_tile={index}" for index in range(34)
        ]
        names += [
            "target_discard_count", "target_pre_riichi_discard_count",
            "target_discards_since_riichi",
        ]
        names += [f"target_recent_suit_counts[{index}]" for index in range(4)]
        names += [
            "target_recent_terminal_honor_count",
            "target_recent_tsumogiri_count",
            "target_recent_repeated_type_count",
            "target_consecutive_tsumogiri_run",
        ]
        if feature_set == "F3C":
            names += [f"scores_actor_relative[{index}]" for index in range(4)]
            names += [f"actor_placement={value}" for value in PLACEMENTS]
            names += [f"target_placement={value}" for value in PLACEMENTS]
            names += ["actor_score_tied", "target_score_tied",
                      "target_minus_actor_score"]
            names += [
                "actor_gap_above", "actor_gap_above_missing",
                "actor_gap_below", "actor_gap_below_missing",
                "target_gap_above", "target_gap_above_missing",
                "target_gap_below", "target_gap_below_missing",
                "actor_is_dealer",
            ]
            names += [f"kyoku={value}" for value in KYOKU]
            names += ["honba", "kyotaku"]
    return names


def _one_hot(values: list, vocabulary: tuple) -> np.ndarray:
    mapping = {value: index for index, value in enumerate(vocabulary)}
    result = np.zeros((len(values), len(vocabulary)), dtype=np.float32)
    for row, value in enumerate(values):
        result[row, mapping[value]] = 1.0
    return result


def encode_batch(batch, feature_set: str = "F1") -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    data = batch.to_pydict()
    columns = [
        _one_hot(data["candidate_rank"], RANKS),
        _one_hot(data["candidate_suit"], SUITS),
        np.column_stack([data[name] for name in BOOL_COLUMNS]).astype(np.float32),
        np.column_stack([data[name] for name in NUMERIC_COLUMNS]).astype(np.float32),
    ]
    for name, _ in VECTOR_COLUMNS:
        columns.append(np.asarray(data[name], dtype=np.float32))
    columns.extend([
        _one_hot(data["round_wind"], WINDS),
        _one_hot(data["suji_status"], SUJI),
    ])
    for name in ("suji_lower_safe", "suji_upper_safe"):
        values = data[name]
        columns.append(np.asarray([
            [float(value) if value is not None else 0.0, float(value is not None)]
            for value in values
        ], dtype=np.float32))
    columns.append(np.asarray(data["suji_line_safe"], dtype=np.float32))
    if feature_set == "F2":
        present = np.asarray(data["target_discard_present"], dtype=np.float32)
        tile_indices = np.asarray(data["target_discard_tile_indices"], dtype=np.int16)
        tile_one_hot = np.zeros((len(present), 20 * 34), dtype=np.float32)
        rows, slots = np.nonzero(present)
        tile_one_hot[rows, slots * 34 + tile_indices[rows, slots]] = 1.0
        columns.extend([
            present,
            tile_one_hot,
            np.asarray(data["target_discard_tsumogiri"], dtype=np.float32),
            np.asarray(data["target_discard_is_riichi"], dtype=np.float32),
            np.column_stack([
                data["target_discard_count"],
                data["target_discards_since_riichi"],
            ]).astype(np.float32),
        ])
    elif feature_set in {"F2C", "F3C"}:
        declaration = np.asarray(
            data["target_riichi_declaration_tile_index"], dtype=np.int16)
        declaration_one_hot = np.zeros((len(declaration), 34), dtype=np.float32)
        declaration_one_hot[np.arange(len(declaration)), declaration] = 1.0
        columns.extend([
            np.asarray(data["target_tedashi_counts"], dtype=np.float32),
            np.asarray(data["target_tsumogiri_counts"], dtype=np.float32),
            declaration_one_hot,
            np.column_stack([
                data["target_discard_count"],
                data["target_pre_riichi_discard_count"],
                data["target_discards_since_riichi"],
            ]).astype(np.float32),
            np.asarray(data["target_recent_suit_counts"], dtype=np.float32),
            np.column_stack([
                data["target_recent_terminal_honor_count"],
                data["target_recent_tsumogiri_count"],
                data["target_recent_repeated_type_count"],
                data["target_consecutive_tsumogiri_run"],
            ]).astype(np.float32),
        ])
        if feature_set == "F3C":
            columns.extend([
                np.asarray(data["scores_actor_relative"], dtype=np.float32),
                _one_hot(data["actor_placement"], PLACEMENTS),
                _one_hot(data["target_placement"], PLACEMENTS),
                np.column_stack([
                    data["actor_score_tied"], data["target_score_tied"],
                    data["target_minus_actor_score"],
                    data["actor_gap_above"], data["actor_gap_above_missing"],
                    data["actor_gap_below"], data["actor_gap_below_missing"],
                    data["target_gap_above"], data["target_gap_above_missing"],
                    data["target_gap_below"], data["target_gap_below_missing"],
                    data["actor_is_dealer"],
                ]).astype(np.float32),
                _one_hot(data["kyoku"], KYOKU),
                np.column_stack([data["honba"], data["kyotaku"]]).astype(
                    np.float32),
            ])
    return (
        np.column_stack(columns),
        np.asarray(data["label_can_ron_candidate"], dtype=np.float32),
        np.asarray(data.get("row_id", []), dtype=str),
        np.asarray(data.get("decision_id", []), dtype=str),
    )


@dataclass
class EncodedSplit:
    x: np.ndarray
    y: np.ndarray
    row_ids: np.ndarray | None
    decision_ids: np.ndarray | None


def load_split(
    path: str | Path,
    cache_dir: str | Path,
    *,
    include_ids: bool = False,
    batch_size: int = 65_536,
    rebuild: bool = False,
    feature_set: str = "F1",
) -> EncodedSplit:
    cache = Path(cache_dir)
    metadata_path = cache / "metadata.json"
    if rebuild and cache.exists():
        shutil.rmtree(cache)
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("feature_set", "F1") != feature_set:
            raise ValueError("encoded cache belongs to a different feature set")
        return EncodedSplit(
            np.load(cache / "x.npy", mmap_mode="r+"),
            np.load(cache / "y.npy", mmap_mode="r+"),
            np.load(cache / "row_ids.npy", mmap_mode="r") if metadata["include_ids"] else None,
            np.load(cache / "decision_ids.npy", mmap_mode="r") if metadata["include_ids"] else None,
        )

    dataset = ds.dataset(Path(path), format="parquet")
    rows = dataset.count_rows()
    cache.mkdir(parents=True, exist_ok=True)
    width = len(feature_names(feature_set))
    x_out = np.lib.format.open_memmap(
        cache / "x.npy", mode="w+", dtype=np.float32, shape=(rows, width))
    y_out = np.lib.format.open_memmap(
        cache / "y.npy", mode="w+", dtype=np.float32, shape=(rows,))
    row_out = decision_out = None
    if include_ids:
        row_out = np.lib.format.open_memmap(
            cache / "row_ids.npy", mode="w+", dtype="S64", shape=(rows,))
        decision_out = np.lib.format.open_memmap(
            cache / "decision_ids.npy", mode="w+", dtype="S64", shape=(rows,))
    columns = list(MODEL_COLUMNS)
    if feature_set == "F2":
        columns += list(F2_COLUMNS)
    elif feature_set in {"F2C", "F3C"}:
        columns += list(F2C_COLUMNS)
        if feature_set == "F3C":
            columns += list(F3C_COLUMNS)
    if include_ids:
        columns += ["row_id", "decision_id"]
    offset = 0
    for batch in dataset.to_batches(columns=columns, batch_size=batch_size):
        x, y, row_ids, batch_decision_ids = encode_batch(batch, feature_set)
        stop = offset + len(y)
        x_out[offset:stop] = x
        y_out[offset:stop] = y
        if include_ids:
            row_out[offset:stop] = row_ids.astype("S64")
            decision_out[offset:stop] = batch_decision_ids.astype("S64")
        offset = stop
    if offset == 0:
        raise ValueError(f"no rows found in {path}")
    x_out.flush(); y_out.flush()
    if include_ids:
        row_out.flush(); decision_out.flush()
    metadata_path.write_text(json.dumps({
        "rows": rows, "width": width, "include_ids": include_ids,
        "feature_set": feature_set,
    }, indent=2), encoding="utf-8")
    return EncodedSplit(x_out, y_out, row_out, decision_out)


@dataclass
class Standardizer:
    mean: np.ndarray
    scale: np.ndarray

    @classmethod
    def fit(cls, x: np.ndarray, feature_set: str = "F1") -> "Standardizer":
        # Only count-valued inputs are standardized. One-hots, Booleans, and
        # applicability flags retain their exact 0/1 interpretation.
        mean = np.zeros(x.shape[1], dtype=np.float32)
        scale = np.ones(x.shape[1], dtype=np.float32)
        start = len(RANKS) + len(SUITS) + len(BOOL_COLUMNS)
        stop = start + len(NUMERIC_COLUMNS) + sum(width for _, width in VECTOR_COLUMNS)
        mean[start:stop] = x[:, start:stop].mean(axis=0, dtype=np.float64)
        scale[start:stop] = x[:, start:stop].std(axis=0, dtype=np.float64)
        scale[scale < 1e-8] = 1.0
        if feature_set == "F2":
            # The two behavioral counts are appended after Boolean/one-hot
            # history fields and are the only additional scaled inputs.
            for index in (-2, -1):
                mean[index] = x[:, index].mean(dtype=np.float64)
                scale[index] = x[:, index].std(dtype=np.float64)
                if scale[index] < 1e-8:
                    scale[index] = 1.0
        elif feature_set in {"F2C", "F3C"}:
            # Appended layout: 68 histogram counts, 34 declaration one-hots,
            # then 11 compact count summaries.
            numeric_indices = list(range(128, 196)) + list(range(230, 241))
            for index in numeric_indices:
                mean[index] = x[:, index].mean(dtype=np.float64)
                scale[index] = x[:, index].std(dtype=np.float64)
                if scale[index] < 1e-8:
                    scale[index] = 1.0
            if feature_set == "F3C":
                # Scores, score difference, four gap values, honba, kyotaku.
                for index in [*range(241, 245), 255, 256, 258, 260, 262,
                              269, 270]:
                    mean[index] = x[:, index].mean(dtype=np.float64)
                    scale[index] = x[:, index].std(dtype=np.float64)
                    if scale[index] < 1e-8:
                        scale[index] = 1.0
        return cls(mean, scale)

    def transform(self, x: np.ndarray) -> np.ndarray:
        return ((x - self.mean) / self.scale).astype(np.float32, copy=False)

    def transform_inplace(self, x: np.ndarray, batch_size: int = 65_536) -> None:
        for start in range(0, len(x), batch_size):
            batch = x[start:start + batch_size]
            np.subtract(batch, self.mean, out=batch)
            np.divide(batch, self.scale, out=batch)
        if hasattr(x, "flush"):
            x.flush()

    def save(self, path: Path, feature_set: str = "F1") -> None:
        path.write_text(json.dumps({
            "feature_set": feature_set,
            "feature_names": feature_names(feature_set),
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
        }), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Standardizer":
        value = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            np.asarray(value["mean"], dtype=np.float32),
            np.asarray(value["scale"], dtype=np.float32),
        )
