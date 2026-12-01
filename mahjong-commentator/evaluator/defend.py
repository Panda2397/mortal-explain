"""Deterministic, decision-time defensive evidence for discard candidates."""

from collections import Counter
from copy import deepcopy

from evaluator.shanten import index_to_tile, tile_to_index
from evaluator.dora import dora_from_indicator


# Houou cheat-sheet priors.  These are intentionally kept as transparent
# constants rather than presented as a fitted/calibrated model.
OPEN_TENPAI_BY_TURN = {
    4: (0.01, 0.07, 0.28, 0.77),
    8: (0.04, 0.27, 0.53, 0.88),
    12: (0.12, 0.46, 0.69, 0.92),
    16: (0.19, 0.55, 0.73, 0.91),
}
UNSUJI_DANGER = {1: 0.14, 2: 0.09, 3: 0.10, 4: 0.08, 5: 0.08,
                  6: 0.08, 7: 0.10, 8: 0.09, 9: 0.14}
SUJI_DANGER = {1: 0.06, 2: 0.02, 3: 0.04, 4: 0.05, 5: 0.05,
                6: 0.05, 7: 0.04, 8: 0.02, 9: 0.06}


def normalize_tile(tile: str) -> str:
    """Return the structural tile type, merging red and ordinary fives."""
    return index_to_tile(tile_to_index(tile))


def _normalized_unique(tiles) -> list[str]:
    return sorted(
        {normalize_tile(tile) for tile in tiles if tile != "?"},
        key=tile_to_index,
    )


def enumerate_sequence_wait_patterns(tile: str) -> list[dict]:
    """Enumerate local two-tile shapes that the tile could complete.

    These are local patterns only; they do not claim that an opponent can
    assemble a complete hand around the shape.
    """
    candidate = normalize_tile(tile)
    index = tile_to_index(candidate)
    if index >= 27:
        return []
    suit = candidate[1]
    rank = int(candidate[0])
    patterns = []
    for start in range(max(1, rank - 2), min(rank, 7) + 1):
        sequence = [start, start + 1, start + 2]
        required = [value for value in sequence if value != rank]
        position = sequence.index(rank)
        other_winning = None
        if position == 1:
            kind = "kanchan"
        elif position == 0 and start == 7:
            kind = "penchan"
        elif position == 2 and start == 1:
            kind = "penchan"
        else:
            kind = "ryanmen"
            other_rank = rank + 3 if position == 0 else rank - 3
            other_winning = f"{other_rank}{suit}"
        patterns.append({
            "kind": kind,
            "required_tiles": [f"{value}{suit}" for value in required],
            "other_winning_tile": other_winning,
        })
    return patterns


def visible_tile_counts(hand: list[str], visible_tiles: list[str]) -> list[int]:
    """Count information visible to the acting player and validate it."""
    counts = Counter(
        tile_to_index(tile)
        for tile in hand + visible_tiles
        if tile != "?"
    )
    invalid = {
        index_to_tile(index): count
        for index, count in counts.items()
        if count > 4
    }
    if invalid:
        details = ", ".join(
            f"{tile}={count}" for tile, count in sorted(invalid.items())
        )
        raise ValueError(f"Visible tile count exceeds four: {details}")
    return [counts.get(index, 0) for index in range(34)]


def _pattern_evidence(pattern: dict) -> dict:
    evidence = {
        "kind": pattern["kind"],
        "required_tiles": pattern["required_tiles"].copy(),
    }
    if pattern.get("other_winning_tile") is not None:
        evidence["other_winning_tile"] = pattern["other_winning_tile"]
    return evidence


def _value_for_player(values: dict, player: int, default=None):
    return values.get(player, values.get(str(player), default))


def _interpolated_open_tenpai(turn: int, calls: int) -> float:
    """Interpolate the cheat-sheet open/dama tenpai table."""
    calls = max(0, min(int(calls), 3))
    turn = max(4, min(int(turn), 16))
    anchors = sorted(OPEN_TENPAI_BY_TURN)
    lower = max(value for value in anchors if value <= turn)
    upper = min(value for value in anchors if value >= turn)
    if lower == upper:
        return OPEN_TENPAI_BY_TURN[lower][calls]
    fraction = (turn - lower) / (upper - lower)
    low = OPEN_TENPAI_BY_TURN[lower][calls]
    high = OPEN_TENPAI_BY_TURN[upper][calls]
    return low + fraction * (high - low)


def _dora_multiplier(tile: str, dora_tiles: list[str], *, riichi: bool) -> tuple[float, str]:
    index = tile_to_index(tile)
    best = (1.0, "none")
    for dora in dora_tiles:
        dora_index = tile_to_index(dora)
        if index == dora_index:
            return (1.5 if riichi else 1.8, "dora")
        if index < 27 and dora_index < 27 and index // 9 == dora_index // 9:
            distance = abs(index - dora_index)
            if distance == 1 and best[0] < (1.3 if riichi else 1.5):
                best = (1.3 if riichi else 1.5, "dorasoba_1")
            elif distance == 2 and best[0] < 1.1:
                best = (1.1, "dorasoba_2")
    return best


def _risk_estimate(*, decision: dict, opponent: int, normalized: str,
                   counts: list[int], genbutsu: bool, suji_status: str,
                   one_chance: bool, riichi_state: dict) -> dict:
    """Return a transparent Houou-derived heuristic, not a calibrated model."""
    turn = int(decision.get("turn") or 1)
    declared = bool(riichi_state.get("declared") or riichi_state.get("accepted"))
    meld_counts = decision.get("meld_count_by_player", {})
    calls = int(_value_for_player(meld_counts, opponent, 0) or 0)
    tenpai = 1.0 if declared else _interpolated_open_tenpai(turn, calls)

    index = tile_to_index(normalized)
    factors = []
    if genbutsu:
        conditional = 0.0
        base_kind = "genbutsu"
    elif index >= 27:
        hand_copies = sum(tile_to_index(tile) == index for tile in decision["hand"])
        public_copies = max(0, counts[index] - hand_copies)
        conditional = (0.03, 0.02, 0.01, 0.0)[min(public_copies, 3)]
        base_kind = f"honor_{min(public_copies, 3)}_public"
    else:
        rank = int(normalized[0])
        unsafe = UNSUJI_DANGER[rank]
        safe = SUJI_DANGER[rank]
        if suji_status == "full":
            conditional = safe
            base_kind = "suji"
        elif suji_status == "partial":
            conditional = (unsafe + safe) / 2
            base_kind = "partial_suji_midpoint"
        else:
            conditional = unsafe
            base_kind = "musuji"

    if conditional and one_chance:
        multiplier = 0.5 if turn <= 6 else 0.25 if turn <= 11 else 0.1
        conditional *= multiplier
        factors.append({"name": "one_chance", "multiplier": multiplier})

    dora_tiles = [
        dora_from_indicator(tile)
        for tile in decision.get("dora_indicators", [])
    ]
    dora_multiplier, dora_relation = _dora_multiplier(
        normalized, dora_tiles, riichi=declared,
    )
    conditional *= dora_multiplier
    if dora_multiplier != 1.0:
        factors.append({
            "name": dora_relation,
            "multiplier": dora_multiplier,
        })
    conditional = min(conditional, 1.0)
    combined = tenpai * conditional
    return {
        "model": "houou_cheat_sheet_heuristic_v1",
        "calibrated": False,
        "tenpai_probability": tenpai,
        "conditional_deal_in_probability": conditional,
        "deal_in_probability": combined,
        "tenpai_basis": "riichi_certain" if declared else "open_tenpai_table_interpolated",
        "base_danger_kind": base_kind,
        "opponent_meld_count": calls,
        "turn": turn,
        "factors": factors,
        "limitations": [
            "aggregate Houou heuristic; not a calibrated candidate-discard model",
            "kabe is evidence-only because the repository has no kabe percentage",
            "multi-opponent risks are not independent or summed",
        ],
    }


def extract_defense_evidence(decision: dict, candidate: str) -> dict:
    """Build observable deterministic evidence against all opponents.

    This is the shared training/inference boundary.  It deliberately excludes
    the historical heuristic probability estimate and uses no hidden hand
    information.
    """
    player = decision["player"]
    normalized = normalize_tile(candidate)
    counts = visible_tile_counts(
        decision["hand"],
        decision.get("visible_tiles", decision.get("_known_public_tiles", [])),
    )
    candidate_index = tile_to_index(normalized)
    patterns = enumerate_sequence_wait_patterns(normalized)

    blocked_patterns = []
    kabe_tiles = set()
    one_chance_patterns = []
    one_chance_tiles = set()
    remaining_patterns = []
    for pattern in patterns:
        required = pattern["required_tiles"]
        walls = [tile for tile in required if counts[tile_to_index(tile)] == 4]
        chances = [tile for tile in required if counts[tile_to_index(tile)] == 3]
        if walls:
            evidence = _pattern_evidence(pattern)
            evidence["blocked_by"] = walls
            blocked_patterns.append(evidence)
            kabe_tiles.update(walls)
        else:
            remaining_patterns.append(_pattern_evidence(pattern))
            if chances:
                evidence = _pattern_evidence(pattern)
                evidence["limited_by"] = chances
                one_chance_patterns.append(evidence)
                one_chance_tiles.update(chances)

    rivers = decision.get("discards_by_player", {})
    riichi_states = decision.get("riichi_by_player", {})
    post_riichi = decision.get("post_riichi_safe_tiles", {})
    opponents = []
    for opponent in range(4):
        if opponent == player:
            continue
        river = rivers.get(opponent, rivers.get(str(opponent), []))
        passed = post_riichi.get(opponent, post_riichi.get(str(opponent), []))
        established_safe = _normalized_unique(list(river) + list(passed))
        safe_set = set(established_safe)

        ryanmen = [p for p in patterns if p["kind"] == "ryanmen"]
        eliminated = []
        supporting = []
        for pattern in ryanmen:
            support = pattern["other_winning_tile"]
            if support in safe_set:
                evidence = _pattern_evidence(pattern)
                evidence["safe_other_winning_tile"] = support
                eliminated.append(evidence)
                supporting.append(support)
        if not ryanmen:
            suji_status = "not_applicable"
        elif not eliminated:
            suji_status = "none"
        elif len(eliminated) == len(ryanmen):
            suji_status = "full"
        else:
            suji_status = "partial"

        state = _value_for_player(riichi_states, opponent, {})
        genbutsu = normalized in safe_set
        suji_lines = []
        for suit in "mps":
            for lower in range(1, 7):
                upper = lower + 3
                endpoints = (f"{lower}{suit}", f"{upper}{suit}")
                safe = any(tile in safe_set for tile in endpoints)
                suji_lines.append({
                    "lower": endpoints[0],
                    "upper": endpoints[1],
                    "safe": safe,
                    "live": not safe,
                })
        opponents.append({
            "player_id": opponent,
            "riichi": {
                "declared": bool(state.get("declared", False)),
                "accepted": bool(state.get("accepted", False)),
                "declaration_tile": state.get("declaration_tile"),
                "declaration_turn": state.get("declaration_turn"),
            },
            "genbutsu": genbutsu,
            "genbutsu_evidence": {
                "own_river_tiles": _normalized_unique(river),
                "post_riichi_passed_tiles": _normalized_unique(passed),
            },
            "suji": {
                "status": suji_status,
                "supporting_tiles": _normalized_unique(supporting),
                "lines": suji_lines,
                "remaining_live_count": sum(
                    line["live"] for line in suji_lines
                ),
                "eliminated_ryanmen_patterns": eliminated,
                "remaining_ryanmen_patterns": [
                    _pattern_evidence(pattern)
                    for pattern in ryanmen
                    if pattern["other_winning_tile"] not in safe_set
                ],
            },
            "kabe": {
                "supporting_tiles": sorted(kabe_tiles, key=tile_to_index),
                "blocked_patterns": deepcopy(blocked_patterns),
                "remaining_sequence_patterns": deepcopy(remaining_patterns),
            },
            "one_chance": {
                "supporting_tiles": sorted(
                    one_chance_tiles, key=tile_to_index
                ),
                "affected_patterns": deepcopy(one_chance_patterns),
            },
        })

    visible = counts[candidate_index]
    return {
        "normalized_tile": normalized,
        "visible_copies": visible,
        "unaccounted_copies": 4 - visible,
        "is_honor": candidate_index >= 27,
        "is_terminal": candidate_index < 27 and int(normalized[0]) in (1, 9),
        "sequence_wait_patterns": deepcopy(patterns),
        "opponents": opponents,
    }


def analyze_defense_candidate(decision: dict, candidate: str) -> dict:
    """Add the legacy transparent risk heuristic to shared evidence."""
    result = extract_defense_evidence(decision, candidate)
    counts = visible_tile_counts(
        decision["hand"],
        decision.get("visible_tiles", decision.get("_known_public_tiles", [])),
    )
    riichi_states = decision.get("riichi_by_player", {})
    for item in result["opponents"]:
        opponent = item["player_id"]
        state = _value_for_player(riichi_states, opponent, {})
        item["risk_estimate"] = _risk_estimate(
            decision=decision,
            opponent=opponent,
            normalized=result["normalized_tile"],
            counts=counts,
            genbutsu=item["genbutsu"],
            suji_status=item["suji"]["status"],
            one_chance=bool(item["one_chance"]["affected_patterns"]),
            riichi_state=state,
        )
    return result
