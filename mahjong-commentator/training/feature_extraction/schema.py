"""Arrow schema for F1 candidate-target samples."""

from __future__ import annotations

import pyarrow as pa


SCHEMA = pa.schema([
    pa.field("schema_version", pa.string(), nullable=False),
    pa.field("split", pa.string(), nullable=False),
    pa.field("game_id", pa.string(), nullable=False),
    pa.field("game_hash", pa.string(), nullable=False),
    pa.field("row_id", pa.string(), nullable=False),
    pa.field("round_index", pa.int16(), nullable=False),
    pa.field("event_index", pa.int32(), nullable=False),
    pa.field("actor", pa.int8(), nullable=False),
    pa.field("target", pa.int8(), nullable=False),
    pa.field("candidate", pa.string(), nullable=False),
    pa.field("candidate_normalized", pa.string(), nullable=False),
    pa.field("candidate_is_red", pa.bool_(), nullable=False),
    pa.field("actual_discard", pa.string(), nullable=False),
    pa.field("candidate_was_actual", pa.bool_(), nullable=False),
    pa.field("turn_number", pa.int16(), nullable=False),
    pa.field("global_discard_number", pa.int16(), nullable=False),
    pa.field("round_wind", pa.string()),
    pa.field("kyoku", pa.int8()),
    pa.field("dealer", pa.int8()),
    pa.field("honba", pa.int16(), nullable=False),
    pa.field("kyotaku", pa.int16(), nullable=False),
    pa.field("riichi_opponent_count", pa.int8(), nullable=False),
    pa.field("visible_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("dora_tile_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("actor_hand_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("candidate_tile_index", pa.int8(), nullable=False),
    pa.field("candidate_rank", pa.int8(), nullable=False),
    pa.field("candidate_suit", pa.string(), nullable=False),
    pa.field("candidate_is_terminal", pa.bool_(), nullable=False),
    pa.field("candidate_is_honor", pa.bool_(), nullable=False),
    pa.field("candidate_is_yakuhai", pa.bool_(), nullable=False),
    pa.field("candidate_visible_count", pa.int8(), nullable=False),
    pa.field("candidate_is_dora", pa.bool_(), nullable=False),
    pa.field("candidate_dora_count", pa.int8(), nullable=False),
    pa.field("candidate_is_red_dora", pa.bool_(), nullable=False),
    pa.field("candidate_dora_proximity_1", pa.bool_(), nullable=False),
    pa.field("candidate_dora_proximity_2", pa.bool_(), nullable=False),
    pa.field("target_is_dealer", pa.bool_(), nullable=False),
    pa.field("genbutsu", pa.bool_(), nullable=False),
    pa.field("suji_status", pa.string(), nullable=False),
    pa.field("suji_lower_safe", pa.bool_()),
    pa.field("suji_upper_safe", pa.bool_()),
    pa.field("possible_ryanmen_pattern_count", pa.int8(), nullable=False),
    pa.field("suji_eliminated_ryanmen_count", pa.int8(), nullable=False),
    pa.field("suji_remaining_ryanmen_count", pa.int8(), nullable=False),
    pa.field("suji_line_safe", pa.list_(pa.bool_(), 18), nullable=False),
    pa.field("suji_line_live", pa.list_(pa.bool_(), 18), nullable=False),
    pa.field("remaining_live_suji_count", pa.int8(), nullable=False),
    pa.field("sequence_pattern_count", pa.int8(), nullable=False),
    pa.field("ryanmen_pattern_count", pa.int8(), nullable=False),
    pa.field("kanchan_pattern_count", pa.int8(), nullable=False),
    pa.field("penchan_pattern_count", pa.int8(), nullable=False),
    pa.field("kabe_eliminated_pattern_count", pa.int8(), nullable=False),
    pa.field("one_chance_affected_pattern_count", pa.int8(), nullable=False),
    pa.field("remaining_sequence_pattern_count", pa.int8(), nullable=False),
    pa.field("label_actual_tenpai", pa.bool_(), nullable=False),
    pa.field("label_structural_waits", pa.list_(pa.string()), nullable=False),
    pa.field("label_permanent_furiten", pa.bool_(), nullable=False),
    pa.field("label_riichi_furiten", pa.bool_(), nullable=False),
    pa.field("label_candidate_is_structural_wait", pa.bool_(), nullable=False),
    pa.field("label_can_ron_candidate", pa.int8(), nullable=False),
    pa.field("label_reliable", pa.bool_(), nullable=False),
    pa.field("label_limitation", pa.string()),
])


# Strict model-ready F1v2 export.  Identity/debug fields and privileged labels
# intentionally remain in the audit F1 schema above, not in this schema.
F1V2_SCHEMA = pa.schema([
    pa.field("schema_version", pa.string(), nullable=False),
    pa.field("split", pa.string(), nullable=False),
    pa.field("row_id", pa.string(), nullable=False),
    pa.field("decision_id", pa.string(), nullable=False),
    pa.field("candidate_rank", pa.int8(), nullable=False),
    pa.field("candidate_suit", pa.string(), nullable=False),
    pa.field("candidate_is_terminal", pa.bool_(), nullable=False),
    pa.field("candidate_is_honor", pa.bool_(), nullable=False),
    pa.field("candidate_is_yakuhai", pa.bool_(), nullable=False),
    pa.field("turn_number", pa.int16(), nullable=False),
    pa.field("round_wind", pa.string()),
    pa.field("riichi_opponent_count", pa.int8(), nullable=False),
    pa.field("visible_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("dora_tile_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("candidate_visible_count", pa.int8(), nullable=False),
    pa.field("candidate_dora_count", pa.int8(), nullable=False),
    pa.field("candidate_dora_proximity_1", pa.bool_(), nullable=False),
    pa.field("candidate_dora_proximity_2", pa.bool_(), nullable=False),
    pa.field("target_is_dealer", pa.bool_(), nullable=False),
    pa.field("genbutsu", pa.bool_(), nullable=False),
    pa.field("suji_status", pa.string(), nullable=False),
    pa.field("suji_lower_safe", pa.bool_()),
    pa.field("suji_upper_safe", pa.bool_()),
    pa.field("suji_eliminated_ryanmen_count", pa.int8(), nullable=False),
    pa.field("suji_line_safe", pa.list_(pa.bool_(), 18), nullable=False),
    pa.field("remaining_live_suji_count", pa.int8(), nullable=False),
    pa.field("kabe_eliminated_pattern_count", pa.int8(), nullable=False),
    pa.field("one_chance_affected_pattern_count", pa.int8(), nullable=False),
    pa.field("label_can_ron_candidate", pa.int8(), nullable=False),
])


# Audited primary F2 view: the exact F1v2 columns plus observable target
# discard behavior. Padding values are always masked by target_discard_present.
_F1V2_INPUT_FIELDS = list(F1V2_SCHEMA)[:-1]
F2_SCHEMA = pa.schema([
    *_F1V2_INPUT_FIELDS,
    pa.field("target_discard_present", pa.list_(pa.bool_(), 20), nullable=False),
    pa.field("target_discard_tile_indices", pa.list_(pa.int8(), 20), nullable=False),
    pa.field("target_discard_tsumogiri", pa.list_(pa.bool_(), 20), nullable=False),
    pa.field("target_discard_is_riichi", pa.list_(pa.bool_(), 20), nullable=False),
    pa.field("target_discard_count", pa.int8(), nullable=False),
    pa.field("target_discards_since_riichi", pa.int8(), nullable=False),
    pa.field("label_can_ron_candidate", pa.int8(), nullable=False),
])


# Compact behavioral alternative to F2W. The Parquet source fields remain
# interpretable counts/indices; the model encoder one-hots declaration identity.
F2C_SCHEMA = pa.schema([
    *_F1V2_INPUT_FIELDS,
    pa.field("target_tedashi_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("target_tsumogiri_counts", pa.list_(pa.uint8(), 34), nullable=False),
    pa.field("target_riichi_declaration_tile_index", pa.int8(), nullable=False),
    pa.field("target_discard_count", pa.int8(), nullable=False),
    pa.field("target_pre_riichi_discard_count", pa.int8(), nullable=False),
    pa.field("target_discards_since_riichi", pa.int8(), nullable=False),
    pa.field("target_recent_suit_counts", pa.list_(pa.uint8(), 4), nullable=False),
    pa.field("target_recent_terminal_honor_count", pa.int8(), nullable=False),
    pa.field("target_recent_tsumogiri_count", pa.int8(), nullable=False),
    pa.field("target_recent_repeated_type_count", pa.int8(), nullable=False),
    pa.field("target_consecutive_tsumogiri_run", pa.int8(), nullable=False),
    pa.field("label_can_ron_candidate", pa.int8(), nullable=False),
])


# Strategic context layered on the compact behavioral representation.
_F2C_INPUT_FIELDS = list(F2C_SCHEMA)[:-1]
F3C_SCHEMA = pa.schema([
    *_F2C_INPUT_FIELDS,
    pa.field("scores_actor_relative", pa.list_(pa.int32(), 4), nullable=False),
    pa.field("actor_placement", pa.int8(), nullable=False),
    pa.field("target_placement", pa.int8(), nullable=False),
    pa.field("actor_score_tied", pa.bool_(), nullable=False),
    pa.field("target_score_tied", pa.bool_(), nullable=False),
    pa.field("target_minus_actor_score", pa.int32(), nullable=False),
    pa.field("actor_gap_above", pa.int32(), nullable=False),
    pa.field("actor_gap_above_missing", pa.bool_(), nullable=False),
    pa.field("actor_gap_below", pa.int32(), nullable=False),
    pa.field("actor_gap_below_missing", pa.bool_(), nullable=False),
    pa.field("target_gap_above", pa.int32(), nullable=False),
    pa.field("target_gap_above_missing", pa.bool_(), nullable=False),
    pa.field("target_gap_below", pa.int32(), nullable=False),
    pa.field("target_gap_below_missing", pa.bool_(), nullable=False),
    pa.field("actor_is_dealer", pa.bool_(), nullable=False),
    pa.field("kyoku", pa.int8(), nullable=False),
    pa.field("honba", pa.int16(), nullable=False),
    pa.field("kyotaku", pa.int16(), nullable=False),
    pa.field("label_can_ron_candidate", pa.int8(), nullable=False),
])
