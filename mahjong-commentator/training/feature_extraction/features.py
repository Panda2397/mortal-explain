"""F1 observable feature rows and accepted-Riichi legal-Ron labels."""

from __future__ import annotations

import hashlib
from collections import Counter

from evaluator.defend import extract_defense_evidence, visible_tile_counts
from evaluator.dora import dora_from_indicator
from evaluator.shanten import tile_to_index
from training.feature_extraction import SCHEMA_VERSION
from training.feature_extraction.state import FullInformationReplay, normalize


def _target_item(evidence: dict, target: int) -> dict:
    return next(
        item for item in evidence["opponents"]
        if item["player_id"] == target
    )


def _directional_suji(candidate: str, item: dict) -> tuple[bool | None, bool | None]:
    index = tile_to_index(candidate)
    if index >= 27:
        return None, None
    rank = int(normalize(candidate)[0])
    eliminated = {
        pattern["safe_other_winning_tile"]
        for pattern in item["suji"]["eliminated_ryanmen_patterns"]
    }
    possible = [
        pattern["other_winning_tile"]
        for pattern in item["suji"]["eliminated_ryanmen_patterns"]
        + item["suji"]["remaining_ryanmen_patterns"]
    ]
    lower_possible = [tile for tile in possible if int(tile[0]) < rank]
    upper_possible = [tile for tile in possible if int(tile[0]) > rank]
    lower = None if not lower_possible else any(tile in eliminated for tile in lower_possible)
    upper = None if not upper_possible else any(tile in eliminated for tile in upper_possible)
    return lower, upper


def _candidate_kind(tile: str) -> tuple[int, str, bool, bool]:
    index = tile_to_index(tile)
    if index >= 27:
        return 0, "honor", False, True
    normalized = normalize(tile)
    rank = int(normalized[0])
    return rank, normalized[1], rank in {1, 9}, False


def _dora_features(candidate: str, indicators: list[str]) -> tuple[list[int], int, bool, bool]:
    dora_tiles = [normalize(dora_from_indicator(tile)) for tile in indicators]
    counts = Counter(tile_to_index(tile) for tile in dora_tiles)
    candidate_index = tile_to_index(candidate)
    proximity_1 = False
    proximity_2 = False
    if candidate_index < 27:
        for tile in dora_tiles:
            dora_index = tile_to_index(tile)
            if dora_index < 27 and dora_index // 9 == candidate_index // 9:
                distance = abs(dora_index - candidate_index)
                proximity_1 |= distance == 1
                proximity_2 |= distance == 2
    return (
        [counts[index] for index in range(34)],
        counts[candidate_index],
        proximity_1,
        proximity_2,
    )


def build_f1_row(
    *,
    replay: FullInformationReplay,
    decision: dict,
    game_id: str,
    game_hash: str,
    split: str,
    candidate: str,
    target: int,
) -> dict:
    public = decision["public"]
    evidence = extract_defense_evidence(public, candidate)
    item = _target_item(evidence, target)
    privileged = decision["privileged"][target]
    if not privileged["actual_tenpai"]:
        raise ValueError(
            f"accepted-Riichi target {target} is not structurally tenpai"
        )
    normalized = evidence["normalized_tile"]
    rank, suit, terminal, honor = _candidate_kind(candidate)
    lower_suji, upper_suji = _directional_suji(candidate, item)
    patterns = evidence["sequence_wait_patterns"]
    kinds = Counter(pattern["kind"] for pattern in patterns)
    dora_counts, candidate_dora, proximity_1, proximity_2 = _dora_features(
        candidate, public["dora_indicators"]
    )
    visible_counts = visible_tile_counts(
        public["hand"], public["visible_tiles"]
    )
    round_info = public["round"]
    target_wind = replay.seat_wind(target)
    yakuhai = honor and (
        normalized in {"P", "F", "C"}
        or normalized == round_info.get("bakaze")
        or normalized == target_wind
    )
    waits = privileged["waits"]
    furiten = privileged["permanent_furiten"] or privileged["riichi_furiten"]
    can_ron = normalized in waits and not furiten
    line_safe = [line["safe"] for line in item["suji"]["lines"]]
    line_live = [line["live"] for line in item["suji"]["lines"]]
    actual = decision["actual_discard"]
    row_key = (
        f"{game_hash}:{decision['round_index']}:{decision['event_index']}:"
        f"{decision['actor']}:{target}:{candidate}"
    )
    decision_key = (
        f"{game_hash}:{decision['round_index']}:{decision['event_index']}:"
        f"{decision['actor']}:{target}"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "split": split,
        "game_id": game_id,
        "game_hash": game_hash,
        "row_id": hashlib.sha256(row_key.encode("utf-8")).hexdigest(),
        "decision_id": hashlib.sha256(decision_key.encode("utf-8")).hexdigest(),
        "round_index": decision["round_index"],
        "event_index": decision["event_index"],
        "actor": decision["actor"],
        "target": target,
        "candidate": candidate,
        "candidate_normalized": normalized,
        "candidate_is_red": candidate.endswith("r"),
        "actual_discard": actual,
        "candidate_was_actual": candidate == actual,
        "turn_number": public["turn"],
        "global_discard_number": public["global_discard_number"],
        "round_wind": round_info.get("bakaze"),
        "kyoku": round_info.get("kyoku"),
        "dealer": round_info.get("oya"),
        "honba": round_info.get("honba", 0),
        "kyotaku": round_info.get("kyotaku", 0),
        "riichi_opponent_count": sum(
            state["accepted"] for player, state in public["riichi_by_player"].items()
            if player != decision["actor"]
        ),
        "visible_counts": visible_counts,
        "dora_tile_counts": dora_counts,
        "actor_hand_counts": [
            Counter(tile_to_index(tile) for tile in public["hand"])[index]
            for index in range(34)
        ],
        "candidate_tile_index": tile_to_index(candidate),
        "candidate_rank": rank,
        "candidate_suit": suit,
        "candidate_is_terminal": terminal,
        "candidate_is_honor": honor,
        "candidate_is_yakuhai": yakuhai,
        "candidate_visible_count": evidence["visible_copies"],
        "candidate_is_dora": candidate_dora > 0,
        "candidate_dora_count": candidate_dora,
        "candidate_is_red_dora": candidate.endswith("r"),
        "candidate_dora_proximity_1": proximity_1,
        "candidate_dora_proximity_2": proximity_2,
        "target_is_dealer": target == round_info.get("oya"),
        "genbutsu": item["genbutsu"],
        "suji_status": item["suji"]["status"],
        "suji_lower_safe": lower_suji,
        "suji_upper_safe": upper_suji,
        "possible_ryanmen_pattern_count": (
            len(item["suji"]["eliminated_ryanmen_patterns"])
            + len(item["suji"]["remaining_ryanmen_patterns"])
        ),
        "suji_eliminated_ryanmen_count": len(
            item["suji"]["eliminated_ryanmen_patterns"]
        ),
        "suji_remaining_ryanmen_count": len(
            item["suji"]["remaining_ryanmen_patterns"]
        ),
        "suji_line_safe": line_safe,
        "suji_line_live": line_live,
        "remaining_live_suji_count": item["suji"]["remaining_live_count"],
        "sequence_pattern_count": len(patterns),
        "ryanmen_pattern_count": kinds["ryanmen"],
        "kanchan_pattern_count": kinds["kanchan"],
        "penchan_pattern_count": kinds["penchan"],
        "kabe_eliminated_pattern_count": len(item["kabe"]["blocked_patterns"]),
        "one_chance_affected_pattern_count": len(
            item["one_chance"]["affected_patterns"]
        ),
        "remaining_sequence_pattern_count": len(
            item["kabe"]["remaining_sequence_patterns"]
        ),
        "label_actual_tenpai": privileged["actual_tenpai"],
        "label_structural_waits": sorted(waits, key=tile_to_index),
        "label_permanent_furiten": privileged["permanent_furiten"],
        "label_riichi_furiten": privileged["riichi_furiten"],
        "label_candidate_is_structural_wait": normalized in waits,
        "label_can_ron_candidate": int(can_ron),
        "label_reliable": True,
        "label_limitation": None,
    }


def build_f2_row(**kwargs) -> dict:
    """Build cumulative F2 = strict F1v2 source fields + target behavior."""
    decision = kwargs["decision"]
    target = kwargs["target"]
    row = build_f1_row(**kwargs)
    history = decision["public"]["discard_history_by_player"][target]
    if len(history) > 20:
        raise ValueError(
            f"target discard history exceeds audited F2 width: {len(history)} > 20"
        )
    declaration_positions = [
        index for index, item in enumerate(history)
        if item["is_riichi_discard"]
    ]
    if len(declaration_positions) != 1:
        raise ValueError(
            "accepted-Riichi target must have exactly one declaration discard"
        )
    width = 20
    present = [True] * len(history) + [False] * (width - len(history))
    tile_indices = [tile_to_index(item["tile"]) for item in history]
    tile_indices += [0] * (width - len(history))
    tsumogiri = [bool(item["tsumogiri"]) for item in history]
    tsumogiri += [False] * (width - len(history))
    is_riichi = [bool(item["is_riichi_discard"]) for item in history]
    is_riichi += [False] * (width - len(history))
    declaration = declaration_positions[0]
    row.update({
        "target_discard_present": present,
        "target_discard_tile_indices": tile_indices,
        "target_discard_tsumogiri": tsumogiri,
        "target_discard_is_riichi": is_riichi,
        "target_discard_count": len(history),
        "target_discards_since_riichi": len(history) - declaration - 1,
    })
    return row


def build_f2c_row(**kwargs) -> dict:
    """Build cumulative compact F2C features from observable target history."""
    decision = kwargs["decision"]
    target = kwargs["target"]
    row = build_f1_row(**kwargs)
    history = decision["public"]["discard_history_by_player"][target]
    declarations = [
        index for index, item in enumerate(history)
        if item["is_riichi_discard"]
    ]
    if len(declarations) != 1:
        raise ValueError(
            "accepted-Riichi target must have exactly one declaration discard"
        )
    declaration = declarations[0]
    tedashi_counts = [0] * 34
    tsumogiri_counts = [0] * 34
    for item in history:
        index = tile_to_index(item["tile"])
        destination = tsumogiri_counts if item["tsumogiri"] else tedashi_counts
        destination[index] += 1
    recent = history[-6:]
    recent_suits = [0] * 4
    recent_indices = []
    terminal_honor = 0
    for item in recent:
        index = tile_to_index(item["tile"])
        recent_indices.append(index)
        suit = 3 if index >= 27 else index // 9
        recent_suits[suit] += 1
        terminal_honor += int(index >= 27 or index % 9 in {0, 8})
    run = 0
    for item in reversed(history):
        if not item["tsumogiri"]:
            break
        run += 1
    row.update({
        "target_tedashi_counts": tedashi_counts,
        "target_tsumogiri_counts": tsumogiri_counts,
        "target_riichi_declaration_tile_index": tile_to_index(
            history[declaration]["tile"]
        ),
        "target_discard_count": len(history),
        "target_pre_riichi_discard_count": declaration,
        "target_discards_since_riichi": len(history) - declaration - 1,
        "target_recent_suit_counts": recent_suits,
        "target_recent_terminal_honor_count": terminal_honor,
        "target_recent_tsumogiri_count": sum(
            bool(item["tsumogiri"]) for item in recent
        ),
        "target_recent_repeated_type_count": (
            len(recent_indices) - len(set(recent_indices))
        ),
        "target_consecutive_tsumogiri_run": run,
    })
    return row


def _placement_and_gaps(scores: list[int], player: int) -> tuple[int, bool, int, bool, int, bool]:
    score = scores[player]
    placement = 1 + sum(value > score for value in scores)
    tied = scores.count(score) > 1
    above = [value - score for value in scores if value > score]
    below = [score - value for value in scores if value < score]
    return (
        placement, tied,
        min(above) if above else 0, not above,
        min(below) if below else 0, not below,
    )


def build_f3c_row(**kwargs) -> dict:
    """Build F3C = compact behavior plus observable strategic context."""
    decision = kwargs["decision"]
    actor = decision["actor"]
    target = kwargs["target"]
    row = build_f2c_row(**kwargs)
    round_info = decision["public"]["round"]
    scores = round_info.get("scores")
    if not isinstance(scores, list) or len(scores) != 4:
        raise ValueError("F3C requires four decision-time public scores")
    actor_place, actor_tied, actor_above, actor_above_missing, actor_below, actor_below_missing = (
        _placement_and_gaps(scores, actor)
    )
    target_place, target_tied, target_above, target_above_missing, target_below, target_below_missing = (
        _placement_and_gaps(scores, target)
    )
    row.update({
        "scores_actor_relative": [scores[(actor + offset) % 4] for offset in range(4)],
        "actor_placement": actor_place,
        "target_placement": target_place,
        "actor_score_tied": actor_tied,
        "target_score_tied": target_tied,
        "target_minus_actor_score": scores[target] - scores[actor],
        "actor_gap_above": actor_above,
        "actor_gap_above_missing": actor_above_missing,
        "actor_gap_below": actor_below,
        "actor_gap_below_missing": actor_below_missing,
        "target_gap_above": target_above,
        "target_gap_above_missing": target_above_missing,
        "target_gap_below": target_below,
        "target_gap_below_missing": target_below_missing,
        "actor_is_dealer": actor == round_info.get("oya"),
        "kyoku": round_info["kyoku"],
        "honba": round_info.get("honba", 0),
        "kyotaku": round_info.get("kyotaku", 0),
    })
    return row
