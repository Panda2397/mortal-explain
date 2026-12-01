# Defensive Training Feature Extraction Plan

Category: **Danger**

Status: **proposal awaiting user approval**  
Component: `Mortal/mahjong-commentator/training` (pipeline) and
`Mortal/datasets` (raw acquisition and persistent design documents)  
Last updated: 2026-11-27  
Implementation state: **no feature-extraction code has been implemented**

This document is the persistent source of truth for the defensive training
feature extractor. Future agents must read this document, `metrics.md`, and
`training_plan.md` before changing the component. Any approved design change
must be recorded here and, after implementation begins, in
`implementation_progress.md`.

## 1. Research Alignment and Scope

The initial experiment defined by `metrics.md` and `training_plan.md` predicts
conditional tile danger against an opponent whose accepted Riichi makes their
tenpai status known:

```text
P(legal Ron on candidate | accepted Riichi, observable state)
```

The extractor will produce data for logistic-regression and MLP models, but it
will not implement model training, probability calibration, SHAP, expected
value calculations, or multi-opponent risk aggregation.

The initial extraction policy is:

- Split complete games into training, validation, and test sets before sample
  extraction.
- Remove duplicate games before splitting.
- Generate a separate sample for every eligible decision, legal discard
  candidate, and accepted-Riichi target opponent.
- Include consecutive decisions after Riichi.
- Use one shared feature schema for all target opponents.
- Use only information observable immediately before the candidate discard as
  model input.
- Use hidden hands only for ground-truth generation and validation.
- Preserve fixed held-out game sets for all later model comparisons.

The duplicated "Training Data Sampling Strategy" chapter in
`training_plan.md` is treated as one set of requirements.

## 2. Existing Repository Structure and Reusable Functions

### 2.1 Existing dataset files

| File | Current responsibility | Planned treatment |
| --- | --- | --- |
| `Mortal/datasets/main.py` | Streams `hhim8826/tenhou-houou-mjai` and prints ten games | Keep as the downloader/raw MJAI acquisition entry point; do not turn it into the training CLI |
| `Mortal/datasets/danger/metrics.md` | Evaluation methodology and split requirements | Normative research reference; do not alter for implementation |
| `Mortal/datasets/danger/training_plan.md` | Model scope, sample granularity, features, and sampling | Normative research reference; do not alter unless research methodology changes |
| `Mortal/datasets/danger/feature_extraction_plan.md` | Persistent extractor design and approval record | Canonical danger-extractor design and approval record |

### 2.2 Existing Mahjong commentator code

The relevant implementation is under `Mortal/mahjong-commentator`.

| Existing symbol | Location | Reuse decision |
| --- | --- | --- |
| `tile_to_index`, `index_to_tile`, `calculate_shanten` | `evaluator/shanten.py` | Reuse for 34-type structural representation and tenpai checks |
| `dora_from_indicator` | `evaluator/dora.py` | Reuse for indicator-to-Dora conversion |
| `normalize_tile` | `evaluator/defend.py` | Reuse unchanged; merges red and ordinary fives structurally while callers preserve physical identity separately |
| `enumerate_sequence_wait_patterns` | `evaluator/defend.py` | Reuse unchanged for Ryanmen, Kanchan, Penchan, Kabe, and One Chance evidence |
| `visible_tile_counts` | `evaluator/defend.py` | Reuse unchanged, feeding it the replay state's exact decision-time public inventory |
| `analyze_defense_candidate` | `evaluator/defend.py` | Refactor minimally so deterministic observable evidence is callable separately from the current heuristic risk estimate |
| `normalize_yaku_context` | `evaluator/yaku_detector/context.py` | Reuse to construct scorer input from a hidden hand and fixed melds |
| `score_completed_hand` | `evaluator/yaku_detector/scoring.py` | Extend or wrap for label generation because current code omits situational Riichi yaku |
| `analyze_tenpai_legality` | `evaluator/yaku_detector/tenpai.py` | Reuse its structural approach, not its output unchanged; temporary furiten is currently unknown |
| `load_mjai_log` | `parser/mjai_parser.py` | Reuse unchanged for individual JSONL raw files; add training-side streaming adapters for directories or dataset records |
| `MJAIParser` | `parser/mjai_parser.py` | Use as behavioral reference only; it reconstructs one player's private hand and lacks the full training state |

`analyze_defense_candidate` will not be used wholesale as the training-row
schema. It correctly exposes deterministic evidence, but also emits
hand-authored danger percentages. Its deterministic portion should be exposed
through a small shared function (for example `extract_defense_evidence`) used
by both inference and training. The existing function can call the shared
function and then add its legacy risk estimate, preserving current behavior.
Training consumes shared evidence only, not assumed danger probabilities.

Existing tests in `tests/test_defense.py`, `tests/test_p0_evaluation.py`, and
`tests/test_yaku_detector.py` establish useful behavior for red normalization,
called discard counting, Riichi state, meld representation, and scorer-backed
wait validation.

### 2.3 Functions requiring modification or wrapping

| Function/module | Proposed action | Reason |
| --- | --- | --- |
| `evaluator.defend.analyze_defense_candidate` | Extract its deterministic candidate/opponent evidence into a public shared function; retain the current function as a compatibility wrapper that adds `_risk_estimate` | Training and inference must calculate identical Suji, Kabe, Genbutsu, One Chance, and visible-count evidence without treating heuristic percentages as features |
| `evaluator.defend.enumerate_sequence_wait_patterns` | No rule change; add stable typed fields only if needed by the shared evidence contract | Existing structural logic is reusable |
| `evaluator.defend.visible_tile_counts` | No modification expected | Existing red normalization and four-copy validation are suitable when replay visibility is correct |
| `parser.mjai_parser.MJAIParser` | Leave its working single-player inference behavior intact | Expanding it with hidden state would mix inference and label-only responsibilities |
| `evaluator.yaku_detector.scoring.score_completed_hand` | Prefer a training-only wrapper; otherwise add backward-compatible optional situational flags such as accepted Riichi | The current scorer deliberately omits situational yaku and is not sufficient unchanged for legal-Ron labels |
| `evaluator.yaku_detector.tenpai.analyze_tenpai_legality` | Reuse its structural wait/yaku approach, then layer chronological furiten in training-only code | It currently reports temporary furiten as unknown and does not reconstruct Riichi furiten |
| `evaluator.shanten`, `evaluator.dora` | No modification expected | Existing pure functions cover the required structural operations |

If a wrapper can avoid changing `score_completed_hand`, that is preferred. Any
evaluator modification must preserve existing APIs and pass the complete
commentator test suite.

### 2.4 Dependency impact

The raw downloader in `Mortal/datasets` depends on Hugging Face `datasets`. The
training pipeline will run in the `mahjong-commentator` environment, which
already declares `mahjong==2.0.0`. Compact Parquet batch writing will add an
explicit `pyarrow` dependency unless it is already guaranteed by another
declared dependency. The preferred boundary is that the downloader persists raw
MJAI and training reads those files, so the training package need not depend on
Hugging Face `datasets`. All dependency changes must be minimal and recorded in
`implementation_progress.md` after approval.

## 3. Proposed Implementation Architecture

### 3.1 Repository boundary

`Mortal/datasets` owns downloading and raw MJAI storage. It does not perform
feature extraction or import commentator evaluators. The feature extractor,
label generator, Parquet writer, and later model-training code live under
`Mortal/mahjong-commentator/training`, where they can reuse the existing parser
and evaluator modules without copying Mahjong rules.

The persistent plan remains at
`Mortal/datasets/danger/feature_extraction_plan.md` because that location was
explicitly requested. The plan and later progress log are documentation, not
pipeline implementation or derived training data.

### 3.2 Runtime layers

The implementation will use a small, layered pipeline:

```text
stream raw MJAI games
        |
        v
canonicalize + content-hash games
        |
        v
deduplicate + assign complete-game split
        |
        v
chronological four-player replay
        |
        v
immutable pre-discard decision snapshot
        |
        +------------------------+
        |                        |
        v                        v
legal candidate generation   hidden label generation
        |                        |
        +-----------+------------+
                    v
        observable feature extraction
                    |
                    v
          schema validation + Parquet batches
```

The main boundaries are:

1. **Shared observable evaluator** under `evaluator` owns deterministic Suji,
   Kabe, Genbutsu, One Chance, Dora, and visible-count evidence used identically
   by interactive inference and offline extraction.
2. **Training replay state** owns full-information event interpretation and
   chronology. Inference paths must never import it.
3. **Candidate legality** owns normal, post-call, Riichi, and Kuikae discard
   restrictions.
4. **Observable feature extraction** adapts a public decision view to the shared
   evaluator contract and cannot access hidden opponent hands.
5. **Ground truth** receives a separate privileged snapshot and exists only
   under `training`.
6. **Pipeline and writer** combine outputs only at the final row boundary and
   validate the declared schema.

The separation between observable and privileged views is intentional: it
prevents accidental leakage more reliably than relying only on naming
conventions.

## 4. Proposed File Structure and Responsibilities

```text
Mortal/
|-- datasets/
|   |-- main.py                         # downloader/acquisition only
|   |-- raw/                            # unmodified raw MJAI files
|   |-- metrics.md
|   |-- training_plan.md
|   |-- feature_extraction_plan.md
|   `-- implementation_progress.md      # create only after approval
`-- mahjong-commentator/
    |-- evaluator/
    |   `-- defend.py                    # shared observable defense evidence
    |-- parser/
    |   `-- mjai_parser.py               # existing inference parser
    |-- training/
    |   |-- __init__.py
    |   |-- feature_extraction/
    |   |   |-- __init__.py
    |   |   |-- tiles.py
    |   |   |-- state.py
    |   |   |-- legality.py
    |   |   |-- observable.py
    |   |   |-- ground_truth.py
    |   |   |-- schema.py
    |   |   |-- split.py
    |   |   `-- pipeline.py
    |   `-- extract_defense_features.py  # offline extraction CLI
    `-- tests/
        |-- fixtures/training/*.jsonl
        |-- test_training_state.py
        |-- test_training_features.py
        |-- test_training_ground_truth.py
        `-- test_training_pipeline.py
```

Responsibilities:

- `Mortal/datasets/main.py`: source download and raw MJAI persistence only. No
  feature, label, or Mahjong evaluation logic.
- `training/extract_defense_features.py`: argument parsing, configuration
  validation, progress display, and extraction-pipeline invocation. No Mahjong
  rules logic.
- `training/feature_extraction/tiles.py`: thin training representations around
  shared evaluator tile helpers; red-five-preserving physical identity and
  normalized 34-type
  identity, tile validation, counts, suit/rank encodings, and Dora relations.
- `training/feature_extraction/state.py`: training-only round lifecycle, four
  concealed hands, draws, discards, calls,
  kans, Dora, Riichi, furiten state transitions, wall accounting, and immutable
  public/privileged snapshots.
- `training/feature_extraction/legality.py`: distinct legal discard candidates,
  accepted-Riichi tsumogiri,
  post-call timing, and Kuikae restrictions.
- `training/feature_extraction/observable.py`: adapts public replay snapshots to
  shared evaluator functions and serializes training features. It must not see
  hidden hands or reimplement Suji, Kabe, Genbutsu, or visible counting.
- `training/feature_extraction/ground_truth.py`: actual tenpai, structural waits,
  yaku-aware Ron legality,
  permanent/temporary/Riichi furiten, reliability status, and the binary label.
- `training/feature_extraction/schema.py`: schema version, typed row definitions,
  PyArrow schema, nested raw
  histories, and conversion/validation helpers.
- `training/feature_extraction/split.py`: canonical event hashing, duplicate
  removal, seeded game-level
  split assignment, and manifest persistence.
- `training/feature_extraction/pipeline.py`: raw-file streaming, eligible-decision
  expansion, batching,
  Parquet writing, counters, progress, and invalid-game reports.
- `tests/fixtures/training`: short, auditable MJAI rounds constructed for exact expected
  state and label tests.

Large refactors of `mahjong-commentator` are out of scope. Because training is
inside that project, it can import evaluator functions without moving or
copying them. Only a small compatibility-preserving separation of deterministic
evidence from heuristic risk in `evaluator/defend.py` is expected.

## 5. Game-State Reconstruction Methodology

### 5.1 State model

Each `start_kyoku` creates a fresh round state containing:

- All four concealed physical hands from `tehais`.
- Per-player ordered discard records.
- Per-player structured melds, including concealed kans.
- Per-player draw tile and whether a discard is tsumogiri or tedashi.
- Riichi declaration, declaration discard, acceptance, and declaration event.
- Dora indicators revealed so far.
- Exact public tile inventory and normalized visible counts.
- Dealer, round wind, hand number, honba, kyotaku, and scores.
- Draw/discard counters and an estimated remaining live-wall count.
- Permanent, temporary, and Riichi furiten state.
- Pending call and temporary Kuikae restrictions.

Events are applied strictly in log order. A training decision snapshot is
created immediately before a `dahai` event is applied. That snapshot contains
the acting player's current hand including the drawn tile or post-call hand,
but excludes the current discard and every future event.

### 5.2 Concealed hands

- At `start_kyoku`, copy each player's `tehais`.
- On `tsumo`, add the physical tile to the actor's hand.
- On `dahai`, snapshot first, then remove the exact physical tile.
- On chi/pon/daiminkan/ankan, remove `consumed` physical tiles.
- On kakan, remove only the added tile and upgrade the existing pon.
- Reject a game when a required hidden tile is `?`, a tile cannot be removed,
  or a normalized tile count exceeds four.

Full-information reconstruction is mandatory for trustworthy labels. Partial
logs may be useful for inference later but are not eligible training sources.

### 5.3 Discards and calls

Each discard record stores:

- Physical and normalized tile.
- `tsumogiri` from MJAI and derived `tedashi = not tsumogiri`.
- Player-local discard number and global event index.
- Whether it is the Riichi declaration discard.
- Whether it was later called and, if so, by whom and with which call type.

A called discard remains in the thrower's ordered river for Genbutsu and
furiten purposes. For visibility, the thrown tile was already public at
`dahai`; the call exposes only consumed concealed tiles. This prevents counting
the claimed tile twice.

### 5.4 Melds and kans

Meld records retain type, actor, target, physical tiles, consumed tiles, called
tile, open/closed status, and event index. Ankan is closed for menzen/yaku
purposes but all four tiles become publicly visible. Kakan upgrades the matching
pon and exposes only the newly added tile.

### 5.5 Riichi

- `reach` marks declaration pending.
- The actor's following discard becomes the declaration tile.
- `reach_accepted` marks successful Riichi and is the initial target-eligibility
  threshold.
- `turns_since_riichi` is measured in the target's discard cycles and a separate
  event/decision distance is retained if needed for auditability.
- Samples before acceptance do not treat the target as an accepted-Riichi
  opponent.

### 5.6 Visible tiles

Visible counts include only information available to the acting player:

- Acting player's current concealed hand.
- Completed public discards, including called discards once.
- Exposed tiles from open melds.
- All tiles of revealed concealed kans.
- Revealed Dora indicators.

Red fives remain identifiable in raw values and red flags but map to ordinary
five indices in the 34-element structural counts.

### 5.7 Remaining wall

The state will count draw events and kans rather than infer from final results.
Because MJAI conventions around rinshan and live-wall reporting must be
validated against real fixtures, output contains both a nullable count and a
reliability Boolean. An uncertain count is `null`, never an invented number.

### 5.8 Furiten state

- **Permanent/discard furiten:** if any current structural wait appears in the
  target's own completed discard history, all Ron waits are furiten.
- **Temporary furiten:** begins when the target passes a provably legal Ron and
  ends at the target's next draw.
- **Riichi furiten:** a passed provably legal Ron after accepted Riichi remains
  for the rest of the round.

A pass is inferred only when the event sequence proves that the target had a
legal Ron opportunity and the hand continued without that target declaring
`hora`. Ambiguous multi-Ron, priority, or malformed sequences make affected
labels unreliable rather than silently negative.

## 6. Complete Feature and Output Schema

The physical Parquet schema may use Arrow nested types, but the logical fields
below are normative. All integer counts are non-negative. Nullable fields use
`null` for unknown values; sentinel integers are prohibited.

### 6.1 Identification and audit columns

| Field | Type | Definition |
| --- | --- | --- |
| `schema_version` | `string` | Feature schema version, initially `1.0.0` |
| `split` | enum `string` | `train`, `validation`, or `test` |
| `game_id` | `string` | Source Houou game identifier |
| `game_hash` | fixed hex `string` | SHA-256 of canonicalized event content for deduplication |
| `round_index` | `int16` | Zero-based round occurrence within the source game |
| `round_id` | `string` | Stable game/round composite identifier |
| `event_index` | `int32` | Zero-based event position of the actual decision discard |
| `decision_id` | `string` | Stable game/round/event/actor identifier |
| `actor` | `int8` | Player making the discard decision, 0-3 |
| `target` | `int8` | Opponent evaluated for danger, 0-3 and not actor |
| `candidate` | `string` | Physical candidate tile, preserving red-five notation |
| `candidate_normalized` | `string` | Structural tile identity with red merged into five |
| `candidate_is_red` | `bool` | Whether the candidate is a red five |
| `actual_discard` | `string` | Historical physical discard; audit/analysis only |
| `candidate_was_actual` | `bool` | Candidate equals the historical physical discard |
| `label_reliable` | `bool` | Whether all rules needed for this row's label were reconstructed |
| `label_limitation` | nullable `string` | Machine-readable reason when label is unreliable |

`actual_discard` and `candidate_was_actual` are not default model inputs. They
are retained to audit candidate coverage and historical selection bias.

### 6.2 Global observable features

| Field | Type | Definition |
| --- | --- | --- |
| `turn_number` | `int16` | Actor's one-based discard decision number in the round |
| `global_discard_number` | `int16` | Number of completed round discards before this decision |
| `round_wind` | enum `int8` | East=0, South=1, West=2, North=3 |
| `kyoku` | `int8` | MJAI hand number |
| `dealer` | `int8` | Dealer player ID |
| `honba` | `int16` | Current repeat counter |
| `kyotaku` | `int16` | Current Riichi-stick counter |
| `remaining_wall` | nullable `int16` | Estimated drawable live-wall tiles before discard |
| `remaining_wall_reliable` | `bool` | Whether the wall count is verified for this log convention |
| `visible_counts` | fixed list `[34] uint8` | Acting-player-visible count of each normalized tile type |
| `dora_indicators` | list `string` | Indicators revealed by this decision |
| `dora_tile_counts` | fixed list `[34] uint8` | Structural Dora types derived from indicators, including repeats |
| `riichi_opponent_count` | `uint8` | Other players with accepted Riichi |
| `actor_hand_counts` | fixed list `[34] uint8` | Acting player's normalized current hand |
| `actor_red_five_counts` | fixed list `[3] uint8` | Red man/pin/sou fives in the acting hand |
| `actor_hand_raw` | list `string` | Physical current hand for audit/future sequence features |

Scores are intentionally omitted from the initial numerical feature set because
they were not requested and may encourage unrelated strategic learning. They
may remain in a separate audit context if required for rule validation.

### 6.3 Opponent-specific observable features

| Field | Type | Definition |
| --- | --- | --- |
| `opponent_discards` | list `struct` | Ordered raw discard records through the current decision |
| `opponent_discard_counts` | fixed list `[34] uint8` | Normalized target river counts |
| `opponent_tsumogiri_history` | list `bool` | Ordered flags aligned with target discards |
| `opponent_tedashi_history` | list `bool` | Complementary ordered flags aligned with target discards |
| `opponent_riichi_declared` | `bool` | Target has emitted `reach` |
| `opponent_riichi_accepted` | `bool` | Target has emitted `reach_accepted` |
| `opponent_riichi_tile` | nullable `string` | Physical declaration discard |
| `opponent_riichi_tile_normalized` | nullable `string` | Structural declaration discard |
| `turns_since_riichi` | nullable `int16` | Completed target discard cycles since declaration discard |
| `opponent_melds` | list `struct` | Ordered structured target melds visible now |
| `opponent_open_meld_count` | `uint8` | Chi, pon, daiminkan, and kakan count; excludes ankan |
| `opponent_total_meld_count` | `uint8` | All fixed melds including ankan |
| `opponent_is_dealer` | `bool` | Target equals dealer |
| `remaining_live_suji_count` | `uint8` | Ryanmen Suji lines not eliminated by target-safe tiles |

Each `opponent_discards` element contains `tile:string`,
`normalized:string`, `tsumogiri:bool`, `tedashi:bool`,
`is_riichi_discard:bool`, `was_called:bool`, `discard_index:int16`, and
`event_index:int32`. Each meld contains type, tiles, called tile, source player,
open status, and event index.

### 6.4 Candidate-specific observable features

| Field | Type | Definition |
| --- | --- | --- |
| `candidate_tile_index` | `uint8` | Normalized 0-33 tile index |
| `candidate_rank` | `uint8` | 1-9 for suited tiles, 0 for honors |
| `candidate_suit` | enum `int8` | Man=0, Pin=1, Sou=2, Honor=3 |
| `candidate_is_terminal` | `bool` | Suited rank is 1 or 9 |
| `candidate_is_honor` | `bool` | Wind or dragon |
| `candidate_is_yakuhai` | `bool` | Current round wind, target seat wind, or dragon |
| `candidate_visible_count` | `uint8` | Visible normalized copies before discard, including actor hand |
| `candidate_is_dora` | `bool` | Structural candidate is current Dora |
| `candidate_dora_count` | `uint8` | Number of indicators making the structural tile Dora |
| `candidate_is_red_dora` | `bool` | Candidate itself is red |
| `candidate_dora_proximity_1` | `bool` | Same suit and one rank from any current Dora |
| `candidate_dora_proximity_2` | `bool` | Same suit and two ranks from any current Dora |
| `genbutsu` | `bool` | Candidate is certainly safe from target due to target-safe public history |

For the initial accepted-Riichi experiment, Genbutsu consists of the target's
own river plus normalized tiles discarded by other players after the target's
accepted Riichi and passed without Ron. The feature is computed only from
events already completed.

### 6.5 Suji features

The six Ryanmen Suji lines per suit are `1-4`, `2-5`, `3-6`, `4-7`, `5-8`, and
`6-9`. Across three suits they form 18 fixed line positions.

| Field | Type | Definition |
| --- | --- | --- |
| `suji_status` | enum `int8` | Not-applicable=0, none=1, half=2, full=3 |
| `suji_lower_counterpart_safe` | nullable `bool` | Lower Ryanmen counterpart is target-safe; null if nonexistent |
| `suji_upper_counterpart_safe` | nullable `bool` | Upper Ryanmen counterpart is target-safe; null if nonexistent |
| `possible_ryanmen_pattern_count` | `uint8` | Candidate's structural Ryanmen patterns before Suji elimination |
| `suji_eliminated_ryanmen_count` | `uint8` | Candidate Ryanmen patterns eliminated by target-safe counterpart tiles |
| `suji_remaining_ryanmen_count` | `uint8` | Possible minus eliminated patterns |
| `suji_line_safe` | fixed list `[18] bool` | Whether each line's relevant outside tile is target-safe |
| `suji_line_live` | fixed list `[18] bool` | Whether each line remains a possible live Ryanmen line under visible counts |

`half` means exactly one of two candidate Ryanmen patterns is eliminated.
Terminals and ranks with only one Ryanmen pattern can therefore be `none` or
`full`, not artificially `half`. Honors are `not-applicable`. Rank and suit
remain separate features so models can learn terminal/middle differences.

### 6.6 Kabe and One Chance features

| Field | Type | Definition |
| --- | --- | --- |
| `sequence_pattern_count` | `uint8` | All local sequences the candidate could complete |
| `ryanmen_pattern_count` | `uint8` | Ryanmen subset |
| `kanchan_pattern_count` | `uint8` | Kanchan subset |
| `penchan_pattern_count` | `uint8` | Penchan subset |
| `kabe_eliminated_pattern_count` | `uint8` | Patterns requiring a tile with four visible copies |
| `one_chance_affected_pattern_count` | `uint8` | Non-Kabe patterns requiring a tile with three visible copies |
| `remaining_sequence_pattern_count` | `uint8` | Patterns not eliminated by Kabe |
| `sequence_pattern_evidence` | list `struct` | Pattern kind, required tiles, Kabe blockers, and One Chance tiles |

Kabe takes precedence: a pattern with a four-copy blocker is eliminated and is
not also counted as One Chance. These are structural evidence counts, not
probability estimates.

### 6.7 Privileged ground-truth columns

These fields are stored under a nested `labels` struct and excluded by default
from model-feature builders except for `can_ron_candidate` as the target.

| Field | Type | Definition |
| --- | --- | --- |
| `labels.actual_tenpai` | `bool` | Hidden target hand has structural shanten zero |
| `labels.structural_waits` | list `string` | All normalized tiles completing the hidden hand structurally |
| `labels.ron_yaku_waits` | list `string` | Structural waits with a valid Ron yaku before furiten |
| `labels.legal_ron_tiles` | list `string` | Ron-yaku waits remaining legal after all furiten |
| `labels.permanent_furiten` | `bool` | Any current structural wait occurs in target's own river |
| `labels.temporary_furiten` | `bool` | Target passed a provably legal Ron since its last draw |
| `labels.riichi_furiten` | `bool` | Accepted-Riichi target previously passed a provably legal Ron |
| `labels.candidate_is_structural_wait` | `bool` | Candidate structurally completes target hand |
| `labels.candidate_has_ron_yaku` | `bool` | Completed hand has a legal yaku before furiten |
| `labels.can_ron_candidate` | `uint8` | Binary target: 1 iff target can legally Ron candidate now |

Opponent concealed hands, actual waits, tenpai state, and furiten state are
never included in the observable feature namespace.

### 6.8 Model matrix policy

The Parquet dataset intentionally preserves nested histories for future feature
engineering. A later, separately versioned matrix builder will choose fixed
numerical columns for LR/MLP. The extractor will not silently flatten or
truncate discard histories. Schema metadata will explicitly identify:

- allowed observable input fields;
- audit-only fields;
- privileged label fields;
- schema and extractor versions.

## 7. Ground-Truth Label Generation Methodology

At every decision snapshot, for each target:

1. Validate its hidden concealed hand, fixed melds, and tile inventory.
2. Compute structural shanten with the existing shanten evaluator.
3. If shanten is zero, try every normalized tile with an available physical
   copy and retain those that produce a complete structure.
4. Score each completed hand as Ron using round wind, target seat wind, fixed
   melds, and the applicable rules.
5. Supply accepted Riichi as a situational yaku. Do not require another yaku
   for an accepted-Riichi target.
6. Determine permanent furiten from the target's complete own river against
   the entire current wait set.
7. Apply reconstructed temporary or Riichi furiten.
8. Produce `legal_ron_tiles` and set `can_ron_candidate` by normalized
   membership.

The binary label is:

```text
1: target can legally Ron the hypothetical candidate at this decision
0: otherwise
```

The absence of an actual Ron is never evidence that the historical discard was
safe. Every hypothetical legal candidate is evaluated against the same hidden
snapshot.

Rules that can change hand legality must be reconstructed from source metadata
or fixed to a documented supported ruleset. Dora and red Dora are bonus han,
not yaku, and cannot make an otherwise yaku-less Ron legal. For accepted
Riichi, Riichi itself supplies yaku. The initial scope does not need to label
chankan because samples are discard decisions, not kan declarations.

Rows with unresolvable rules or ambiguous furiten are written only to the
invalid/unreliable report by default, not to model-ready partitions. An
explicit diagnostic option may preserve them with `label_reliable=false`.

## 8. Data Leakage Prevention

Leakage controls are structural and tested:

1. **Game-level manifest first.** Deduplicate and assign splits before creating
   any decision rows.
2. **Immutable pre-discard snapshots.** Feature extraction occurs before the
   current `dahai` is applied.
3. **Separate public and privileged views.** `defense.py` receives no opponent
   hand or future-event object.
4. **Namespace separation.** Hidden fields exist only inside `labels`.
5. **Explicit model allowlist.** Later matrix generation must select declared
   observable fields rather than drop a blacklist of hidden fields.
6. **No final-result features.** Round outcome, winning player, final hand,
   future Dora, and future calls/discards are unavailable to feature code.
7. **Actual-action isolation.** `actual_discard` and
   `candidate_was_actual` are audit-only and excluded from model inputs.
8. **Split verification.** Tests assert that each game hash appears in exactly
   one split and duplicate event content cannot cross splits.
9. **Snapshot regression tests.** Mutating or appending future events must not
   change previously emitted rows.

## 9. Dataset Storage, Splitting, and Sampling Strategy

### 9.1 Streaming passes

Raw MJAI files produced by `Mortal/datasets/main.py` will not be loaded fully
into memory. The downloader may stream from Hugging Face, but the training
pipeline's input boundary is the persisted raw-file directory.

**Pass 1: manifest**

- Stream raw files/game records up to the configured number of games.
- Parse and canonicalize events.
- Hash canonical event content.
- Keep only compact metadata needed for deduplication and split assignment.
- Assign unique games to train/validation/test using the configured seed.
- Persist the manifest before extraction.

**Pass 2: extraction**

- Stream the raw files again.
- Consult the manifest by game ID/hash.
- Replay one game at a time.
- Accumulate a configurable row batch.
- Write compressed Parquet parts and release the batch.

The manifest may reside in memory for the configured subset because it contains
only IDs, hashes, and split metadata, not event streams or samples. A disk-backed
manifest index can replace it if full-corpus scale makes this material.

### 9.2 Deduplication

Canonical hashing will remove insignificant JSON formatting differences while
preserving event order and values. Source `game_id` alone is insufficient
because duplicate content may have different IDs. The first deterministic
occurrence is retained and duplicates are recorded in manifest statistics.

### 9.3 Split policy

Default proportions follow `metrics.md`:

- Training: 70%
- Validation: 15%
- Testing: 15%

Assignment is seeded and performed on unique complete games. The saved manifest
is the authoritative fixed split for all later models and sample-size
experiments. A chronological split can be added later as an explicit research
configuration; it must not silently replace the random seeded baseline.

The exact proposed deterministic algorithm is specified in
`model_experiment_plan.md`: canonical game hashes are ordered by
`SHA256("<split_seed>:<game_hash>")`, then exact 70/15/15 game-count ranges are
assigned and persisted. Every extracted row inherits its complete game's split.
The manifest, not a later random call, is authoritative.

### 9.4 Sample policy

The initial extractor includes:

- Every eligible decision after at least one target has accepted Riichi.
- Every distinct legal physical discard candidate.
- A separate row for every accepted-Riichi target.
- Consecutive turns without subsampling.

No class balancing, negative downsampling, per-Riichi turn cap, or row shuffle
occurs during extraction. Training-time shuffling and sampling belong to the
future model pipeline. This preserves natural frequencies and enables the
sampling experiments described in `training_plan.md`.

### 9.5 Output layout

```text
<output>/
|-- manifest.parquet
|-- extraction_summary.json
|-- invalid_games.jsonl
|-- train/
|   `-- part-*.parquet
|-- validation/
|   `-- part-*.parquet
`-- test/
    `-- part-*.parquet
```

Parquet parts use a compact compression codec supported by PyArrow, preferably
Zstandard. Output metadata records configuration, seed, source dataset revision
when available, schema version, code version when available, counts, and known
limitations.

These Parquet parts contain the canonical observable superset once. F1/F2/F3
numerical blocks are derived after extraction using training-only fitted
preprocessing as specified in `model_experiment_plan.md`; the extractor does
not independently replay or label games for each feature set.

### 9.6 CLI configuration

Planned arguments include:

- `--input` (raw MJAI file or directory produced under `Mortal/datasets`)
- `--output`
- `--max-games`
- `--seed`
- `--train-ratio`, `--validation-ratio`, `--test-ratio`
- `--batch-rows`
- `--progress-every-games`
- `--riichi-only` / future `--target-filter`
- `--include-unreliable-labels` for diagnostics only

Invalid games do not stop later games. Each report includes game ID, event
index when available, exception category, and concise reason without hidden
data dumps.

## 10. Edge Cases and Known Limitations

### 10.1 Must handle

- Multiple simultaneous accepted-Riichi opponents.
- Actor already in Riichi and therefore restricted to tsumogiri.
- Chi/pon followed by immediate discard and Kuikae restrictions.
- Called Riichi declaration discard remaining in the declaring player's river.
- Red five consumed, called, discarded, used in a kan, or selected as candidate.
- Ankan preserving menzen while exposing all four tiles publicly.
- Kakan upgrading a pon without duplicating meld or public tiles.
- Daiminkan and rinshan event sequences.
- Repeated Dora indicators and kan Dora.
- Multiple Ron/hora events where supported by the log.
- Abortive draws and rounds ending before another decision.
- Structural waits that have no Ron yaku for future non-Riichi extraction.
- Permanent furiten applying to all waits when any wait is in the own river.
- Temporary furiten ending on the target's next draw.
- Riichi furiten persisting after a passed legal Ron.
- Four visible copies and impossible fifth-copy candidates.
- Duplicate physical candidates in the actor hand.

### 10.2 Known limitations before fixture validation

- Full-information logs are required. A `?` in any hidden state needed for a
  label invalidates the relevant game or round.
- Remaining-wall semantics for rinshan/kans require confirmation against the
  source dataset. Until verified, the field is nullable and reliability gated.
- Temporary-furiten inference depends on event ordering proving a passed legal
  Ron. Ambiguous sequences are not guessed.
- The source ruleset metadata must be inspected. Unsupported local rules or
  missing rule flags can make a label unreliable.
- The existing Python Mahjong scorer must be regression-tested for the Houou
  rules actually present, especially accepted Riichi, open tanyao, double Ron,
  and kan-related cases.
- Human-readable `game_id` uniqueness is not assumed; content hash is the
  deduplication identity.
- Nested raw histories are retained, but fixed-length sequential encodings for
  MLP input are deferred to the future model-matrix component.
- A Riichi-only model must not later be presented as calibrated for Damaten or
  open-tenpai opponents.

## 11. Testing Strategy

Tests will use small synthetic MJAI fixtures plus selected real games that are
manually inspected before large extraction.

### 11.1 Unit tests

- Tile parsing, index round trips, red normalization, and red identity.
- Dora indicator conversion, repeated Dora, and Dora proximity.
- All six Suji lines in each suit.
- None, half, full, and not-applicable Suji.
- Terminal versus middle-tile Ryanmen counts.
- Kabe eliminating exact sequence patterns.
- One Chance affecting only non-Kabe patterns.
- Genbutsu from own river and post-Riichi passed tiles.
- Visible counts with a called discard counted exactly once.
- Legal candidate deduplication, Riichi tsumogiri, and Kuikae.
- Structural tenpai, wait enumeration, yaku, and furiten transitions.

### 11.2 Replay integration tests

- Four-player starting hands and draws remain synchronized.
- Tedashi/tsumogiri histories preserve order.
- Reach, declaration tile, and acceptance are distinct states.
- Chi, pon, daiminkan, ankan, and kakan update hands/melds/visibility exactly.
- Consecutive decisions after Riichi all emit samples.
- Two Riichi opponents produce two rows per candidate with shared global
  features and different opponent features.
- Round reset clears all round-local state.

### 11.3 Ground-truth tests

- Candidate completing a legal accepted-Riichi hand labels 1.
- Non-wait candidate labels 0.
- Actual historical discard can label 1 even if no Ron occurred.
- Permanent furiten makes every candidate label 0.
- Temporary furiten makes every candidate label 0 until the next draw.
- Passed Ron after accepted Riichi causes persistent Riichi furiten.
- A future non-Riichi open hand with no yaku cannot Ron a structural wait.
- Red and normal five candidates share structural Ron legality.

### 11.4 Leakage and split tests

- Future discard, call, Dora, and outcome events cannot change an earlier row.
- Opponent concealed tiles and waits are absent from the observable feature
  object and model allowlist.
- Complete game hashes occur in only one split.
- Duplicate content with different game IDs is retained only once.
- Re-running with the same seed reproduces the manifest.
- Changing batch size does not change row content or split assignment.

### 11.5 Manual validation

Before processing a large dataset:

1. Extract a very small deterministic game set.
2. Select several rows covering normal discard, call, kan, Riichi, Suji,
   Kabe, and furiten.
3. Compare the serialized snapshot with the source event prefix by hand.
4. Independently verify hidden waits and legal Ron labels.
5. Record inspected game/decision IDs and findings in
   `implementation_progress.md`.

## 12. Implementation Milestones

No implementation milestone may begin until the user approves this proposal.

- [x] Inspect `metrics.md`, `training_plan.md`, dataset entry point, parser,
  defensive evaluator, and yaku/tenpai evaluator.
- [x] Create `feature_extraction_plan.md` as the persistent proposal.
- [x] Obtain explicit user approval to begin with F1.
- [x] Create `implementation_progress.md` before changing code.
- [x] Add a shared deterministic defense-evidence API in `evaluator/defend.py`
  while preserving `analyze_defense_candidate` behavior and tests.
- [x] Define F1 dependencies, configuration, and versioned Arrow schema.
- [x] Implement and test F1 tile primitives and defensive pattern features.
- [x] Implement and test four-player chronological replay for F1.
- [x] Implement and test legal candidate generation and Kuikae.
- [ ] Implement general scorer-backed yaku and temporary-furiten ground truth.
  Accepted-Riichi structural/Riichi-furiten labels are implemented for F1.
- [x] Implement manifest deduplication and seeded complete-game splitting.
- [x] Implement streaming batch extraction and Parquet output.
- [x] Add invalid-game reporting and progress summaries.
- [x] Run the complete unit/integration test suite.
- [ ] Manually inspect several extracted situations and record results.
- [x] Run a small end-to-end extraction and validate schema/statistics.
- [x] Update persistent documents with F1 behavior, deviations,
  limitations, and next steps.

## 13. Design Decisions and Justifications

| Decision | Justification |
| --- | --- |
| Use accepted Riichi as the initial target filter | Matches Stage 1 in `training_plan.md`; tenpai and yaku are known under legal play |
| One row per candidate-target pair | Matches the shared-model architecture and supports multiple Riichi opponents without separate schemas |
| Include every legal candidate and consecutive decision | Avoids expert-discard selection bias and follows the recommended initial sampling strategy |
| Split and deduplicate complete games first | Prevents near-identical states from crossing train/validation/test boundaries |
| Use immutable pre-discard snapshots | Provides a precise temporal boundary and prevents future-event leakage |
| Separate public and privileged state objects | Makes hidden-hand leakage difficult by construction |
| Preserve physical tiles but normalize structural counts | Red identity matters as an observable bonus tile; hand structure and copy limits operate on 34 types |
| Retain called tiles in rivers but do not recount visibility | Required for Genbutsu/furiten history and correct public tile counts |
| Store raw histories alongside fixed features | Supports LR/MLP now and future sequence feature engineering without re-extraction |
| Emit counts/evidence, not hand-authored danger percentages | The requested models must learn danger; arbitrary priors would contaminate inputs and evaluation |
| Use nullable values plus reliability flags | Unknown rule state must not be silently encoded as a valid numeric fact |
| Exclude unreliable rows from model-ready output by default | A smaller correct dataset is preferable to silently incorrect labels |
| Persist a split manifest | Keeps validation/test games fixed across baseline, LR, MLP, and dataset-size experiments |
| Do not shuffle during extraction | Preserves deterministic output; training loaders can shuffle without changing held-out membership |
| Keep raw acquisition in `datasets` and executable pipeline code in `mahjong-commentator/training` | Preserves the requested data boundary and enables direct reuse of working evaluator/parser modules |
| Share deterministic observable evidence through `evaluator/defend.py` | Guarantees training/inference feature parity without exposing hidden training state to inference |
| Keep full-information replay and labels under `training` only | Hidden opponent hands and ground truth have no valid role in live inference |

## 14. Unresolved Questions Requiring User Approval

The following choices must be approved before implementation. Recommended
defaults are stated explicitly.

1. **Target eligibility:** Should Stage 1 begin only after `reach_accepted`, as
   proposed, or immediately after the `reach` declaration event?  
   **Recommendation:** require `reach_accepted`.

2. **Unreliable labels:** Should ambiguous rules/furiten rows be excluded from
   Parquet model partitions and retained only in reports, or included with
   `label_reliable=false`?  
   **Recommendation:** exclude by default; allow an explicit diagnostic flag.

3. **Split assignment:** Should the initial baseline use a seeded random
   70/15/15 split from `metrics.md`, or a chronological split?  
   **Recommendation:** seeded random 70/15/15 now, with chronological splitting
   as a later research configuration.

4. **Physical red-five candidates:** If an actor holds both `5m` and `5mr`,
   should they be separate legal candidate rows even though their Ron label and
   structural defensive features are identical?  
   **Recommendation:** separate physical candidates, preserving actual legal
   choices and red-Dora identity.

5. **Yakuhai perspective:** Candidate Yakuhai is proposed relative to the
   target opponent's seat wind and the round wind, because the feature concerns
   the target's potential hand. Should actor-relative Yakuhai also be stored?  
   **Recommendation:** target-relative only for the danger model; add actor
   Yakuhai later only for an offensive/EV model.

6. **Shared evaluator API:** May `evaluator/defend.py` receive the proposed
   backward-compatible refactor that exposes deterministic evidence separately
   while leaving `analyze_defense_candidate` and its heuristic output intact?  
   **Recommendation:** yes. This is the smallest change that guarantees
   observable feature parity between inference and training without duplicating
   Mahjong rules.

7. **Ruleset policy:** If source games do not expose every relevant rule flag,
   should extraction restrict itself to the standard Tenhou Houou rules
   documented for the dataset and reject exceptions?  
   **Recommendation:** yes, record the assumed supported ruleset in output
   metadata and reject evidence that contradicts it.

8. **Wall feature:** If remaining live-wall semantics cannot be verified
   reliably from the dataset, should the field remain in the schema as null or
   be removed entirely from model-ready features?  
   **Recommendation:** retain nullable audit field but exclude it from the
   initial model-feature allowlist until verified.

Approval of this document does not authorize model training. After approval,
the first implementation action will be to create
`Mortal/datasets/danger/implementation_progress.md`, record the approved answers, and
then begin the milestones above.

## 15. Implemented F3C Strategic Extension (2026-11-27)

The approved cumulative strategic extraction is `f3c-4.0.0`, implemented under
`Mortal/mahjong-commentator/training/` and layered on F2C. It stores four
decision-time scores in actor-relative order, actor/target competition-rank
placements and tie flags, target-minus-actor score, nearest score gaps with
missing-boundary flags, actor dealer, kyoku, honba, and kyotaku. F1 already
provides target dealer and round wind, so F3C does not duplicate them.

At `reach_accepted`, replay deducts the public 1,000-point Riichi payment and
increments kyotaku before constructing later decisions. All-last remains
excluded because the raw logs do not expose sufficiently reliable game-length
rules. Hidden reconstruction and labels remain separate from these observable
features. The aligned 1,000-game output is
`Mortal/datasets/processed/f3c_1000`; model training remains a separate step.
