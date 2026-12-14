"""Train LightGBM or CatBoost on a memory-mapped tenpai feature matrix."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import pyarrow.dataset as ds
from scipy import sparse

from training.modeling.evaluate import fit_temperature, metrics, sigmoid
from training.train_tenpai import (
    SCHEMA_VERSIONS,
    encode_pydict,
    feature_names,
    input_columns,
)


@dataclass
class EncodedSplit:
    x: np.ndarray
    y: np.ndarray
    row_ids: np.ndarray | None


def load_sparse_matrix(
    dense: np.ndarray, cache: Path, *, batch_size: int
) -> sparse.csr_matrix:
    """Create an mmap-backed CSR copy, avoiding a second dense RAM copy."""
    metadata_path = cache / "metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if (
            metadata.get("complete") is not True
            or metadata.get("shape") != list(dense.shape)
        ):
            raise ValueError(f"incompatible or incomplete sparse cache: {cache}")
    else:
        cache.mkdir(parents=True, exist_ok=True)
        rows = dense.shape[0]
        indptr = np.lib.format.open_memmap(
            cache / "indptr.npy", mode="w+", dtype=np.int64, shape=(rows + 1,)
        )
        indptr[0] = 0
        for start in range(0, rows, batch_size):
            stop = min(start + batch_size, rows)
            block = np.asarray(dense[start:stop])
            indptr[start + 1 : stop + 1] = np.count_nonzero(block, axis=1)
        np.cumsum(indptr, out=indptr)
        nonzero = int(indptr[-1])
        data = np.lib.format.open_memmap(
            cache / "data.npy", mode="w+", dtype=np.float32, shape=(nonzero,)
        )
        indices = np.lib.format.open_memmap(
            cache / "indices.npy", mode="w+", dtype=np.int32, shape=(nonzero,)
        )
        for start in range(0, rows, batch_size):
            stop = min(start + batch_size, rows)
            block = np.asarray(dense[start:stop])
            row_indices, column_indices = np.nonzero(block)
            first = int(indptr[start])
            last = int(indptr[stop])
            indices[first:last] = column_indices.astype(np.int32, copy=False)
            data[first:last] = block[row_indices, column_indices]
            if start % (batch_size * 32) == 0:
                print(f"sparsified {start:,}/{rows:,}", flush=True)
        data.flush()
        indices.flush()
        indptr.flush()
        metadata_path.write_text(
            json.dumps(
                {"shape": list(dense.shape), "nonzero": nonzero, "complete": True},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    # CatBoost's scipy CSR adapter requires writable buffers even though it
    # does not mutate the caller's matrix during fitting.
    data = np.load(cache / "data.npy", mmap_mode="r+")
    indices = np.load(cache / "indices.npy", mmap_mode="r+")
    indptr = np.load(cache / "indptr.npy", mmap_mode="r+")
    return sparse.csr_matrix((data, indices, indptr), shape=dense.shape, copy=False)


def load_split(
    source: Path,
    cache: Path,
    feature_set: str,
    *,
    include_ids: bool,
    batch_size: int,
) -> EncodedSplit:
    """Build a split cache once, then reopen it without loading it into RAM."""
    metadata_path = cache / "metadata.json"
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        expected = {
            "feature_set": feature_set,
            "include_ids": include_ids,
            "complete": True,
        }
        if any(metadata.get(key) != value for key, value in expected.items()):
            raise ValueError(f"incompatible or incomplete cache: {cache}")
        return EncodedSplit(
            np.load(cache / "x.npy", mmap_mode="r"),
            np.load(cache / "y.npy", mmap_mode="r"),
            np.load(cache / "row_ids.npy", mmap_mode="r") if include_ids else None,
        )

    dataset = ds.dataset(source, format="parquet")
    rows = dataset.count_rows()
    width = len(feature_names(feature_set))
    cache.mkdir(parents=True, exist_ok=True)
    x_out = np.lib.format.open_memmap(
        cache / "x.npy", mode="w+", dtype=np.float32, shape=(rows, width)
    )
    y_out = np.lib.format.open_memmap(
        cache / "y.npy", mode="w+", dtype=np.float32, shape=(rows,)
    )
    row_out = (
        np.lib.format.open_memmap(
            cache / "row_ids.npy", mode="w+", dtype="S64", shape=(rows,)
        )
        if include_ids
        else None
    )
    columns = input_columns(feature_set)
    offset = 0
    for batch in dataset.to_batches(
        columns=columns,
        batch_size=batch_size,
        batch_readahead=1,
        fragment_readahead=1,
    ):
        values = batch.to_pydict()
        encoded = encode_pydict(values, feature_set)
        labels = np.asarray(values["label_structural_tenpai"], dtype=np.float32)
        stop = offset + len(labels)
        x_out[offset:stop] = encoded
        y_out[offset:stop] = labels
        if row_out is not None:
            row_out[offset:stop] = np.asarray(values["row_id"], dtype="S64")
        offset = stop
        if offset % (batch_size * 32) < batch_size:
            print(f"cached {source.name}: {offset:,}/{rows:,}", flush=True)
    if offset != rows:
        raise RuntimeError(f"expected {rows} rows in {source}, encoded {offset}")
    x_out.flush()
    y_out.flush()
    if row_out is not None:
        row_out.flush()
    metadata_path.write_text(
        json.dumps(
            {
                "rows": rows,
                "width": width,
                "feature_set": feature_set,
                "include_ids": include_ids,
                "complete": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return EncodedSplit(x_out, y_out, row_out)


def build_model(family: str, seed: int, threads: int, device: str):
    if family == "lightgbm":
        import lightgbm as lgb

        return lgb.LGBMClassifier(
            objective="binary",
            n_estimators=2000,
            learning_rate=0.03,
            num_leaves=15,
            min_child_samples=200,
            subsample=1.0,
            colsample_bytree=1.0,
            random_state=seed,
            n_jobs=threads,
            deterministic=True,
            force_col_wise=True,
            verbosity=-1,
            device_type=device,
        )
    from catboost import CatBoostClassifier

    return CatBoostClassifier(
        loss_function="Logloss",
        eval_metric="Logloss",
        iterations=2000,
        learning_rate=0.05,
        depth=7,
        l2_leaf_reg=3.0,
        random_seed=seed,
        thread_count=threads,
        od_type="Iter",
        od_wait=75,
        allow_writing_files=False,
        verbose=100,
        task_type=device.upper(),
        devices="0" if device == "gpu" else None,
    )


def fit_model(family: str, model, train: EncodedSplit, validation: EncodedSplit):
    if family == "lightgbm":
        import lightgbm as lgb

        model.fit(
            train.x,
            train.y,
            eval_set=[(validation.x, validation.y)],
            eval_metric="binary_logloss",
            callbacks=[lgb.early_stopping(75), lgb.log_evaluation(50)],
        )
    else:
        model.fit(
            train.x,
            train.y,
            eval_set=(validation.x, validation.y),
            use_best_model=True,
        )


def raw_scores(family: str, model, x: np.ndarray) -> np.ndarray:
    if family == "lightgbm":
        return np.asarray(model.predict(x, raw_score=True), dtype=np.float64)
    return np.asarray(
        model.predict(x, prediction_type="RawFormulaVal"), dtype=np.float64
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("lightgbm", "catboost"), required=True)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--encoded-cache", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--feature-set", choices=("T1", "T2", "T3"), default="T1")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--threads", type=int, default=-1)
    parser.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--batch-size", type=int, default=65_536)
    parser.add_argument(
        "--sparse-cache",
        type=Path,
        help="Optional mmap-backed CSR cache; recommended for the 20K T1 corpus.",
    )
    parser.add_argument("--cache-only", action="store_true")
    parser.add_argument(
        "--row-fraction",
        type=float,
        default=1.0,
        help="Deterministic row fraction per split (clearly recorded in results).",
    )
    args = parser.parse_args()
    if not 0.0 < args.row_fraction <= 1.0:
        parser.error("--row-fraction must be in (0, 1]")

    args.output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    splits = {
        split: load_split(
            args.data / split,
            args.encoded_cache / split,
            args.feature_set,
            include_ids=split == "test",
            batch_size=args.batch_size,
        )
        for split in ("train", "validation", "test")
    }
    source_rows = {key: len(value.y) for key, value in splits.items()}
    print(
        "cached " + ", ".join(f"{key}={len(value.y):,}" for key, value in splits.items()),
        flush=True,
    )
    if args.sparse_cache is not None:
        for split, values in splits.items():
            values.x = load_sparse_matrix(
                values.x, args.sparse_cache / split, batch_size=args.batch_size
            )
        print(
            "sparse "
            + ", ".join(
                f"{key}={value.x.nnz:,} nnz" for key, value in splits.items()
            ),
            flush=True,
        )
    if args.row_fraction < 1.0:
        for split_index, (split, values) in enumerate(splits.items()):
            if split == "test":
                continue
            rng = np.random.default_rng(args.seed + split_index)
            selected = rng.random(len(values.y)) < args.row_fraction
            values.x = values.x[selected]
            values.y = np.asarray(values.y[selected])
            if values.row_ids is not None:
                values.row_ids = np.asarray(values.row_ids[selected])
        print(
            "sampled "
            + ", ".join(
                f"{key}={len(value.y):,}" for key, value in splits.items()
            ),
            flush=True,
        )
    if args.cache_only:
        return

    model_path = args.output / f"{args.family}.joblib"
    checkpoint_path = args.output / "training_checkpoint.json"
    if model_path.exists() and checkpoint_path.exists():
        print("loading completed training checkpoint", flush=True)
        model = joblib.load(model_path)
        training = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    else:
        model = build_model(args.family, args.seed, args.threads, args.device)
        fit_started = time.perf_counter()
        fit_model(args.family, model, splits["train"], splits["validation"])
        training = {
            "seconds": time.perf_counter() - fit_started,
            "best_iteration": int(
                model.best_iteration_
                if args.family == "lightgbm"
                else model.get_best_iteration() + 1
            ),
        }
        joblib.dump(model, model_path)
        checkpoint_path.write_text(json.dumps(training, indent=2) + "\n", encoding="utf-8")

    validation_logits = raw_scores(args.family, model, splits["validation"].x)
    temperature = fit_temperature(validation_logits, splits["validation"].y)
    test_logits = raw_scores(args.family, model, splits["test"].x)
    test_probability = sigmoid(test_logits / temperature)
    names = feature_names(args.feature_set)
    result = {
        "family": args.family,
        "feature_set": args.feature_set,
        "schema_version": SCHEMA_VERSIONS[args.feature_set],
        "seed": args.seed,
        "configuration_source": "fixed_from_prior_screening",
        "feature_count": len(names),
        "feature_hash": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "rows": {key: len(value.y) for key, value in splits.items()},
        "source_rows": source_rows,
        "row_fraction": args.row_fraction,
        "training": training,
        "temperature": temperature,
        "validation_calibrated": metrics(
            splits["validation"].y, sigmoid(validation_logits / temperature)
        ),
        "test_raw": metrics(splits["test"].y, sigmoid(test_logits)),
        "test_calibrated": metrics(splits["test"].y, test_probability),
        "total_seconds": time.perf_counter() - started,
    }
    np.savez_compressed(
        args.output / "test_predictions.npz",
        row_ids=splits["test"].row_ids,
        labels=splits["test"].y,
        logits=test_logits,
    )
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
