"""T1 observable target-state features."""

from __future__ import annotations

import hashlib
from collections import Counter

from evaluator.defend import visible_tile_counts
from evaluator.dora import dora_from_indicator
from evaluator.shanten import tile_to_index
from training.feature_extraction.state import normalize
from training.tenpai_extraction import SCHEMA_VERSION
from training.tenpai_extraction import (
    T2_DISCARD_SLOTS, T2_SCHEMA_VERSION, T3_SCHEMA_VERSION,
)
from training.feature_extraction.features import _placement_and_gaps


def _histogram(history: list[dict], *, tsumogiri: bool) -> list[int]:
    counts = [0] * 34
    for item in history:
        if bool(item["tsumogiri"]) == tsumogiri:
            counts[tile_to_index(item["tile"])] += 1
    return counts


def _recent(history: list[dict]) -> tuple[list[int], int, int, int, int]:
    recent = history[-6:]
    suits = [0, 0, 0, 0]
    indices = []
    terminal_honor = 0
    for item in recent:
        index = tile_to_index(item["tile"])
        indices.append(index)
        suits[3 if index >= 27 else index // 9] += 1
        terminal_honor += int(index >= 27 or index % 9 in {0, 8})
    repetitions = sum(value - 1 for value in Counter(indices).values())
    run = 0
    for item in reversed(history):
        if not item["tsumogiri"]:
            break
        run += 1
    return suits, terminal_honor, sum(i["tsumogiri"] for i in recent), repetitions, run


def build_t1_row(*, replay, decision: dict, game, target: int, label: int) -> dict:
    public = decision["public"]
    history = public["discard_history_by_player"][target]
    melds = public["open_melds_by_player"][target]
    meld_kinds = Counter(item["type"] for item in melds)
    recent = _recent(history)
    visible = visible_tile_counts(public["hand"], public["visible_tiles"])
    dora_counts = [0] * 34
    for marker in public["dora_indicators"]:
        dora_counts[tile_to_index(normalize(dora_from_indicator(marker)))] += 1
    key = (
        f"{game.game_hash}:{decision['round_index']}:"
        f"{decision['event_index']}:{decision['actor']}:{target}"
    )
    round_info = public["round"]
    riichi = public["riichi_by_player"]
    return {
        "schema_version": SCHEMA_VERSION, "split": game.split,
        "game_id": game.game_id, "game_hash": game.game_hash,
        "row_id": hashlib.sha256(key.encode()).hexdigest(),
        "round_index": decision["round_index"],
        "event_index": decision["event_index"], "actor": decision["actor"],
        "target": target, "turn_number": public["turn"],
        "global_discard_number": public["global_discard_number"],
        "target_discard_count": len(history),
        "target_open_meld_count": len(melds),
        "target_nominal_concealed_count": 13 - 3 * len(melds),
        "target_chi_count": meld_kinds["chi"],
        "target_pon_count": meld_kinds["pon"],
        "target_daiminkan_count": meld_kinds["daiminkan"],
        "target_ankan_count": meld_kinds["ankan"],
        "target_kakan_count": meld_kinds["kakan"],
        "target_tedashi_count": sum(not i["tsumogiri"] for i in history),
        "target_tsumogiri_count": sum(i["tsumogiri"] for i in history),
        "target_tedashi_counts": _histogram(history, tsumogiri=False),
        "target_tsumogiri_counts": _histogram(history, tsumogiri=True),
        "target_recent_suit_counts": recent[0],
        "target_recent_terminal_honor_count": recent[1],
        "target_recent_tsumogiri_count": recent[2],
        "target_recent_repeated_type_count": recent[3],
        "target_consecutive_tsumogiri_run": recent[4],
        "visible_counts": visible, "dora_tile_counts": dora_counts,
        "dora_indicator_count": len(public["dora_indicators"]),
        "round_wind": round_info["bakaze"],
        "target_seat_wind": replay.seat_wind(target),
        "target_is_dealer": target == round_info["oya"],
        "other_riichi_count": sum(
            state["declared"] or state["accepted"]
            for player, state in riichi.items() if player != target
        ),
        "label_structural_tenpai": label,
    }


def build_t2_row(**kwargs) -> dict:
    """Add audited fixed-width chronological target discards to T1."""
    row = build_t1_row(**kwargs)
    history = kwargs["decision"]["public"]["discard_history_by_player"][
        kwargs["target"]]
    if len(history) > T2_DISCARD_SLOTS:
        raise ValueError(
            f"target history exceeds T2 width: {len(history)} > {T2_DISCARD_SLOTS}")
    present = [False] * T2_DISCARD_SLOTS
    indices = [0] * T2_DISCARD_SLOTS
    tsumogiri = [False] * T2_DISCARD_SLOTS
    for slot, item in enumerate(history):
        present[slot] = True
        indices[slot] = tile_to_index(item["tile"])
        tsumogiri[slot] = bool(item["tsumogiri"])
    row.update({
        "schema_version": T2_SCHEMA_VERSION,
        "target_discard_present": present,
        "target_discard_tile_indices": indices,
        "target_discard_tsumogiri": tsumogiri,
    })
    return row


def build_t3_row(**kwargs) -> dict:
    """Add decision-time public scores, placement, and round context to T2."""
    row = build_t2_row(**kwargs)
    decision = kwargs["decision"]
    actor = decision["actor"]
    target = kwargs["target"]
    round_info = decision["public"]["round"]
    scores = round_info.get("scores")
    if not isinstance(scores, list) or len(scores) != 4:
        raise ValueError("T3 requires four decision-time public scores")
    actor_values = _placement_and_gaps(scores, actor)
    target_values = _placement_and_gaps(scores, target)
    row.update({
        "schema_version": T3_SCHEMA_VERSION,
        "scores_actor_relative": [scores[(actor + offset) % 4] for offset in range(4)],
        "actor_placement": actor_values[0],
        "actor_score_tied": actor_values[1],
        "actor_gap_above": actor_values[2],
        "actor_gap_above_missing": actor_values[3],
        "actor_gap_below": actor_values[4],
        "actor_gap_below_missing": actor_values[5],
        "target_placement": target_values[0],
        "target_score_tied": target_values[1],
        "target_gap_above": target_values[2],
        "target_gap_above_missing": target_values[3],
        "target_gap_below": target_values[4],
        "target_gap_below_missing": target_values[5],
        "target_minus_actor_score": scores[target] - scores[actor],
        "actor_is_dealer": actor == round_info["oya"],
        "kyoku": round_info["kyoku"],
        "honba": round_info.get("honba", 0),
        "kyotaku": round_info.get("kyotaku", 0),
    })
    return row
