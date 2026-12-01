"""Probability metrics and validation-only temperature calibration."""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.metrics import (
    average_precision_score, brier_score_loss, log_loss, roc_auc_score,
)


def sigmoid(logits: np.ndarray) -> np.ndarray:
    logits = np.clip(logits, -40, 40)
    return 1.0 / (1.0 + np.exp(-logits))


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    result = minimize_scalar(
        lambda log_t: log_loss(labels, sigmoid(logits / np.exp(log_t))),
        bounds=(-4.0, 4.0), method="bounded",
    )
    return float(np.exp(result.x))


def metrics(labels: np.ndarray, probabilities: np.ndarray) -> dict:
    probabilities = np.clip(probabilities, 1e-7, 1 - 1e-7)
    bins = np.minimum((probabilities * 10).astype(int), 9)
    ece = 0.0
    calibration = []
    for index in range(10):
        mask = bins == index
        if not mask.any():
            continue
        predicted = float(probabilities[mask].mean())
        observed = float(labels[mask].mean())
        fraction = float(mask.mean())
        ece += fraction * abs(predicted - observed)
        calibration.append({
            "bin": index, "count": int(mask.sum()),
            "mean_prediction": predicted, "observed_rate": observed,
        })
    return {
        "rows": int(len(labels)), "positives": int(labels.sum()),
        "positive_rate": float(labels.mean()),
        "brier": float(brier_score_loss(labels, probabilities)),
        "log_loss": float(log_loss(labels, probabilities)),
        "roc_auc": float(roc_auc_score(labels, probabilities)),
        "pr_auc": float(average_precision_score(labels, probabilities)),
        "ece_10": float(ece), "calibration_bins": calibration,
    }


def safe_selection_rate(
    labels: np.ndarray, probabilities: np.ndarray, decision_ids: np.ndarray,
) -> dict:
    """Select the first minimum-risk row per target decision deterministically."""
    order = np.argsort(decision_ids, kind="stable")
    selected = []
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and decision_ids[order[end]] == decision_ids[order[start]]:
            end += 1
        group = order[start:end]
        selected.append(group[int(np.argmin(probabilities[group]))])
        start = end
    selected = np.asarray(selected, dtype=int)
    dangerous = int(labels[selected].sum())
    return {
        "decisions": int(len(selected)), "dangerous_selections": dangerous,
        "safe_selection_rate": float(1.0 - dangerous / len(selected)),
    }


def evaluation_subsets(
    labels: np.ndarray,
    probabilities: np.ndarray,
    decision_ids: np.ndarray,
    genbutsu: np.ndarray,
) -> dict:
    non_genbutsu = ~genbutsu.astype(bool)
    decisions_with_genbutsu = set(decision_ids[~non_genbutsu].tolist())
    no_genbutsu_decision = np.asarray([
        value not in decisions_with_genbutsu for value in decision_ids
    ], dtype=bool)
    override = probabilities.copy()
    override[~non_genbutsu] = 0.0
    return {
        "all_candidates": metrics(labels, probabilities),
        "non_genbutsu_candidates": metrics(
            labels[non_genbutsu], probabilities[non_genbutsu]),
        "decisions_without_genbutsu": metrics(
            labels[no_genbutsu_decision], probabilities[no_genbutsu_decision]),
        "safe_selection_raw": safe_selection_rate(
            labels, probabilities, decision_ids),
        "safe_selection_genbutsu_override": safe_selection_rate(
            labels, override, decision_ids),
    }
