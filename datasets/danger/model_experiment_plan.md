# Defensive Model Training and Feature Ablation Experiment Plan

Category: **Danger**

Status: **Six model families compared on 1,000 games; final multi-seed study deferred**  
Project: `Mortal/mahjong-commentator`  
Related documents and raw-data component: `Mortal/datasets`  
Last updated: 2026-11-27  
Implementation state: **F1v2/F2W/F2C/F3C trained on aligned 1,000 games**

This document is the persistent source of truth for defensive-model training and
feature-ablation experiments. It extends, but does not replace, `metrics.md`,
`training_plan.md`, or `feature_extraction_plan.md`. Future agents must read
all four documents and, once created, `implementation_progress.md`.

The 1,000-game run is a pilot result, not the final multi-seed research claim.
F2/F3 architectures, historical baseline work, and final uncertainty analysis
remain proposals requiring later implementation.

## 1. Research Questions and Scope

The initial task remains the approved Stage 1 target:

```text
P(target can legally Ron candidate
  | target has accepted Riichi, observable decision-time state)
```

One sample represents one game split, round, discard decision, legal physical
candidate, and accepted-Riichi target opponent. The experiment asks:

1. **Architecture:** Does a small MLP outperform regularized logistic regression
   on identical features and samples?
2. **Behavior:** Does ordered discard, tedashi/tsumogiri, Riichi, and meld
   behavior improve prediction over traditional defensive evidence?
3. **Strategy:** Do score, placement, dealer, and round context add value beyond
   behavioral features?
4. **Historical baseline:** Do learned models outperform a compatible published
   Houou danger lookup?
5. **Complexity versus value:** Are gains reliable enough to justify added
   feature and inference complexity?

F1 model implementation and pilot execution are now complete. SHAP, F2/F3,
historical-baseline comparison, and final repeated-seed execution remain outside
the completed pilot. Future tenpai and non-Riichi danger models may reuse the pipeline
but require separate task configurations, labels, and artifacts.

## 2. Existing Implementation Status

### 2.1 Existing and reusable

- `Mortal/datasets/main.py` streams the Houou source and remains the raw-data
  acquisition component.
- `metrics.md` specifies complete-game 70/15/15 splitting, Brier score, log
  loss, ROC-AUC, PR-AUC, calibration, safe-selection rate, Genbutsu subsets,
  latency, and game-level uncertainty.
- `training_plan.md` specifies Riichi-only first, all legal candidates,
  consecutive decisions, candidate-target rows, and a shared opponent model.
- `feature_extraction_plan.md` proposes versioned Parquet, split manifests,
  full-information replay, public/privileged separation, and legal-Ron labels.
- `evaluator/defend.py` contains tile normalization, sequence-wait
  enumeration, visible counts, and combined Genbutsu/Suji/Kabe/One Chance
  evidence. Its deterministic evidence still needs the approved small
  separation from heuristic risk for shared training/inference use.
- Existing Shanten, Dora, yaku-context, and completed-hand scoring functions
  are identified for reuse by the extraction plan.

### 2.2 Remaining implementation

F1 extraction, preprocessing, LR/MLP training, temperature calibration,
checkpointing, and pilot evaluation now exist under
`Mortal/mahjong-commentator/training/`. Still unimplemented are the strict B0
adapter, F2/F3 encodings and models, repeated-seed final runs, game bootstrap,
and final comparison plots/tables.

## 3. Experimental Control

All configurations must use:

- The same persisted dataset version and game split manifest.
- The same candidate-target row IDs and labels.
- Preprocessing fitted on training games only.
- Validation games for hyperparameters, early stopping, and calibration.
- A locked test set evaluated only after selection.
- Natural class frequencies in validation and test.
- The same deterministic Genbutsu override policy.
- The same training-seed schedule where stochasticity applies.
- Stored dataset, schema, label, split, code, configuration, and seed IDs.

Extract the complete observable superset once. F1/F2/F3 are versioned column and
encoding manifests consumed by shared code; changing the set must not replay
MJAI or regenerate labels.

## 4. Cumulative Feature Sets

Only observable decision-time fields may enter model matrices. Exclude the
actual historical action, hidden hand, actual tenpai/waits, future events, and
round result.

### 4.1 F1 — Basic defensive features

Status: **F1v2 allowlist approved and implemented on 2026-11-27**. The original
`f1-1.0.0` Parquet remains the broad audit dataset. The separate strict
`f1v2-2.1.0` export contains only the approved source inputs, minimal tracking
columns, and `label_can_ron_candidate`.

#### Candidate identity

| Feature | Encoding |
| --- | --- |
| Suit | One-hot man/pin/sou/honor |
| Rank | One-hot 1-9 plus honor/not-applicable |
| Terminal and honor | Two Booleans |
| Target-relative Yakuhai | Boolean: dragon, round wind, or target seat wind |
| Red Dora identity | Boolean |

The raw 0-33 tile index stays in Parquet but is omitted when complete suit/rank
one-hots are used.

#### Defensive evidence

| Feature | Encoding |
| --- | --- |
| Genbutsu | Boolean |
| Suji status | One-hot not-applicable/none/half/full |
| Directional Suji | Lower-safe and upper-safe Booleans, each with applicability |
| Ryanmen evidence | Possible, Suji-eliminated, and remaining counts |
| Six Suji lines per suit | Fixed 18 safe flags and 18 live flags |
| Remaining live Suji | Integer count |
| Kabe | Eliminated sequence-pattern count |
| One Chance | Affected non-Kabe pattern count |
| Remaining sequence patterns | Integer count |

These call the shared deterministic evaluator and never use its handcrafted
danger percentages.

#### Visibility, Dora, and timing

| Feature | Encoding |
| --- | --- |
| Visible tile counts | Fixed 34 integers, 0-4 |
| Dora tile counts | Fixed 34 integers from currently revealed indicators |
| Candidate Dora count | Integer |
| Dora proximity | Distance-1 and distance-2 Booleans |
| Turn number | Scaled numeric |
| Global discard number | Scaled numeric |

Candidate-visible count is derivable from candidate identity and the 34 counts,
so the default matrix omits the duplicate scalar. Remaining wall is excluded
until MJAI kan/rinshan semantics are verified and the reliability flag is true.

#### Revised primary F1 input allowlist

Following the post-extraction feature audit, the proposed primary F1 matrix is:

| Logical input | Source column(s) | Encoding/reason |
| --- | --- | --- |
| Candidate rank | `candidate_rank` | One-hot rank 1-9 plus honor/not-applicable |
| Candidate suit | `candidate_suit` | One-hot man/pin/sou/honor |
| Terminal | `candidate_is_terminal` | Explicit shared terminal effect for LR |
| Honor | `candidate_is_honor` | Explicit honor effect |
| Target-relative Yakuhai | `candidate_is_yakuhai` | Dragon, round wind, or target seat wind |
| Turn | `turn_number` | Standardized numeric |
| Round wind | `round_wind` | One-hot E/S/W/N |
| Riichi pressure | `riichi_opponent_count` | Small integer count |
| Visible inventory | `visible_counts[34]` | Structural counts 0-4 |
| Dora inventory | `dora_tile_counts[34]` | Revealed actual Dora counts |
| Candidate visible copies | `candidate_visible_count` | Explicit LR-friendly lookup from candidate and visibility vector |
| Candidate Dora multiplicity | `candidate_dora_count` | Integer; replaces redundant `candidate_is_dora` |
| Dora proximity | `candidate_dora_proximity_1`, `candidate_dora_proximity_2` | Same-suit distance from actual Dora |
| Target dealer | `target_is_dealer` | Opponent context without absolute player ID |
| Genbutsu | `genbutsu` | Deterministic safety evidence |
| Candidate Suji category | `suji_status` | One-hot not-applicable/none/half/full |
| Directional Suji | `suji_lower_safe`, `suji_upper_safe` | Boolean plus null/applicability flags |
| Suji elimination | `suji_eliminated_ryanmen_count` | Candidate-specific eliminated Ryanmen count |
| All opponent Suji lines | `suji_line_safe[18]` | Opponent-wide safe-line state |
| Remaining live Suji | `remaining_live_suji_count` | Interpretable opponent-wide aggregate |
| Kabe | `kabe_eliminated_pattern_count` | Candidate sequence patterns blocked by four visible copies |
| One Chance | `one_chance_affected_pattern_count` | Non-Kabe patterns constrained by three visible copies |

Although `candidate_visible_count` and `remaining_live_suji_count` can be
derived from larger vectors, they remain in the primary F1 input because they
provide direct low-dimensional effects to logistic regression. Their value must
later be checked through ablation.

#### Optional F1 ablation features

These observable fields are not in the primary F1 matrix. Evaluate them only as
predeclared ablations after the primary comparison:

| Field(s) | Reason for uncertainty |
| --- | --- |
| `global_discard_number` | Overlaps with actor `turn_number`, but calls can make them differ |
| `candidate_is_red`, `candidate_is_red_dora` | Red and normal fives have identical binary Ron structure; may matter more for loss/value models |
| `sequence_pattern_count`, `ryanmen_pattern_count`, `kanchan_pattern_count`, `penchan_pattern_count` | Mostly determined by candidate rank; may still help LR |
| `possible_ryanmen_pattern_count`, `suji_remaining_ryanmen_count` | Derivable from rank and eliminated count |
| `remaining_sequence_pattern_count` | Derivable from total patterns and Kabe-eliminated count |

`suji_line_live[18]` is not an ablation feature because it is the exact Boolean
complement of `suji_line_safe[18]` and adds no information.

#### Columns permanently excluded from model inputs

The following remain stored for identity, audit, filtering, or labels but must
never be selected into `X`:

```text
schema_version
split
game_id
game_hash
row_id
event_index
actor
target
dealer
candidate
candidate_normalized
actual_discard
candidate_was_actual

label_actual_tenpai
label_structural_waits
label_permanent_furiten
label_riichi_furiten
label_candidate_is_structural_wait
label_reliable
label_limitation
```

`label_can_ron_candidate` is the target `y`, never an input. Rows with
`label_reliable=false` are excluded before matrix creation.

The following are also excluded from primary F1 because they belong to later
strategic/offensive modeling or duplicate retained information:

```text
round_index
kyoku
honba
kyotaku
actor_hand_counts[34]
candidate_tile_index
candidate_is_dora
suji_line_live[18]
```

`candidate_tile_index` remains useful for audit and joins, but rank/suit are the
approved primary encoding. `actor_hand_counts` is excluded because
`visible_counts` already contains the actor's tiles; hand arrangement is an
offensive choice feature rather than additional opponent-availability evidence.

### 4.2 F2 — Behavioral features

F2 contains F1 plus target-opponent behavior.

#### 20,000-game F2 audit (2026-11-27)

The raw `raw_20000` corpus was profiled before F2 implementation. The audit
examined 1,898,541 distinct eligible target-decision states (before expansion
to candidate rows):

- Target discard-history length was 1-20; no state exceeded 20 discards.
- Every accepted-Riichi target had an identifiable declaration discard.
- No accepted-Riichi target had an open chi, pon, daiminkan, or kakan.
- Ankan was the only target meld: 44,405 ankan occurrences across 43,917
  target-decision states (2.31% of states had at least one meld).
- All observed target discards after the Riichi declaration were tsumogiri.
  Consequently, post-Riichi tedashi is constant in this corpus and must not be
  treated as an independent signal.

This makes the earlier general four-slot meld representation unnecessarily
wide for the current accepted-Riichi task. F2 should encode only behavior that
can vary for a legal accepted-Riichi target.

#### Audited utility classification

| Proposed field | Classification | Decision and reason |
| --- | --- | --- |
| Ordered pre-decision discard tile types | Useful | Core observable target behavior; retain normalized tile type per slot. |
| Per-slot present/padding flag | Useful | Required to distinguish padding from a real tile. |
| Per-slot tsumogiri flag | Useful | Varies substantially before Riichi and captures hand-change behavior. |
| Per-slot Riichi-declaration marker | Useful | Identifies the behavioral boundary in the sequence. |
| Declaration tile and red flag | Potentially useful | Direct LR-friendly summary, but derivable from slots plus declaration marker; evaluate as an ablation rather than duplicate it in the primary block. |
| Target discard count at decision | Useful | Compact sequence-length/timing summary. |
| Target discard cycles since Riichi | Useful | Measures post-Riichi progression; not identical to actor turn or global discards. |
| Ankan count and normalized ankan tile types | Potentially useful | Valid and observable but rare; compact encoding only. Visibility already contains the exposed copies, so test its incremental value. |
| Last-six tsumogiri count | Potentially useful | Derived from slots but supplies a direct aggregate to LR. |
| Last-six terminal/honor and suit counts | Potentially useful | Derived nonlinear summaries that may help LR; include only in a declared summary ablation. |
| Last-six repeated-tile count | Potentially useful | Derived behavioral summary; likely weak after slots. |
| Current consecutive-tsumogiri run | Potentially useful | Compact post-Riichi timing proxy, strongly related to turns-since-Riichi. |
| Discard-called flag | Potentially useful | Public, but describes another player's response more than the target's hand; keep out of primary F2 and test separately. |
| Dora-at-discard flag/count | Potentially useful | Must use indicators visible when that discard occurred. Applying later indicators retroactively is misleading and is prohibited. |
| Red-discard flag | Potentially useful | Preserves physical red-five behavior not represented by normalized tile type. |
| Riichi declared/accepted flags | Not useful | Both are constant true for every Stage-1 target row. |
| Open meld count | Not useful | Constant zero for accepted-Riichi targets. |
| Chi/pon/daiminkan/kakan slots, called tile, source seat | Not useful | Structurally impossible for an accepted-Riichi target and empirically absent. |
| Separate total meld count | Not useful | Equivalent to compact ankan count in this task. |
| Per-slot tedashi flag | Not useful | Exact complement of tsumogiri for a present discard. |
| Per-slot relative-order scalar | Not useful | Exactly determined by the fixed slot index. |
| Declaration missing flag | Not useful for this corpus | Always false after accepted Riichi; retain only as an extraction assertion/audit diagnostic. |
| 24-slot overflow flag | Not useful for this corpus | Always false because the observed maximum is 20; retain an overflow assertion for future datasets, not as a model input while constant. |

#### Revised primary F2 behavioral delta

Subject to user approval, the primary F2 delta is:

1. Twenty chronological target-discard slots, each containing `present`, a
   normalized 34-type tile one-hot, `tsumogiri`, and
   `is_riichi_declaration`.
2. `target_discard_count` and `target_discards_since_riichi` as scaled numeric
   fields.

Twenty slots exactly cover the audited corpus. Extraction must still retain a
non-model audit overflow count and fail schema validation rather than silently
truncate if a future corpus contains a longer history.

The initial optional F2 ablation adds compact `ankan_count`, up to four ankan
tile-type slots, red-discard flags, correctly time-indexed Dora-at-discard
flags, called-discard flags, and last-six summaries. These fields must not be
mixed into the primary F2 result without reporting it as a separate feature
configuration.

#### Superseded broad Riichi and meld proposal

The following records the original broad proposal for traceability. The audit
above supersedes it for the accepted-Riichi Stage-1 model.

| Feature | Encoding |
| --- | --- |
| Riichi declared/accepted | Booleans; accepted is constant in Stage 1 and removed by fitted variance filtering |
| Declaration tile | 34-type one-hot, red flag, missing flag |
| Turns since Riichi | Scaled numeric plus missing flag |
| Open and total meld counts | Integers 0-4 |
| Meld composition | Four chronological fixed slots |

Each meld slot contains: present flag, type one-hot (chi/pon/daiminkan/ankan/
kakan), normalized tile-count vector[34], called-tile one-hot[34], and source
relative-seat one-hot[4]. Four slots are sufficient for a legal hand.

#### Superseded broad ordered discard proposal

Provisionally use **24 chronological target-discard slots**. Each slot contains:

- Present flag.
- Tile one-hot[34] and red flag.
- Tsumogiri and tedashi flags.
- Riichi-declaration-discard and called flags.
- Relative order scaled to [0,1].

An overflow flag is mandatory. Corpus profiling must verify coverage before
schema freeze; increase 24 if overflow is meaningful. Raw nested history remains
in Parquet, so changing the encoder does not require re-extraction.

Use this same flattened representation for LR and MLP in the controlled initial
comparison. Embeddings, RNNs, CNNs, and Transformers are later architectures.

#### Optional recent-pattern ablation

Define “recent” as the last six target discards and derive:

- Tedashi and tsumogiri counts.
- Terminal/honor count.
- Dora/red-Dora discard count.
- Per-suit counts.
- Repeated normalized tile-type count.
- Most-recent-discard tedashi flag.
- Current consecutive-tsumogiri run length.

These deterministic summaries help LR model local behavior and remain identical
for the MLP.

### 4.3 F3C — Compact behavioral plus strategic features

F3C is implemented as F2C plus public score and round context. This avoids
carrying the data-inefficient F2W ordered-slot representation into the primary
strategic experiment. Schema version: `f3c-4.0.0`.

#### Score and placement

Use:

- Four decision-time scores in actor-relative seat order, scaled by 10,000.
- Acting and target placement as one-hot 1st-4th.
- Target-minus-actor score difference.
- Gaps above and below actor, with boundary/missing flags.
- Gaps above and below target, with boundary/missing flags.

Do not also include duplicate standalone actor/target scores: they are already
present in the four-score vector. Placement uses competition rank (`1 +` the
number of strictly greater scores). Tied players share a rank, and explicit
actor/target tie flags retain the ambiguity without an arbitrary seat-order
tie-break.

#### Round context

- Actor dealer Boolean. Target dealer and round wind already exist in F1 and
  are not duplicated.
- Kyoku categorical.
- Honba and Riichi-stick counts.
- All-last remains excluded.

“All-last” means the ruleset's scheduled final hand, not every South 4.
Extensions and game-length rules require metadata. Exclude this field from the
matrix until it is reliable.

### 4.4 Availability and extraction changes

| Category | Status/action |
| --- | --- |
| F1 defense/visibility/Dora | Mostly in proposed schema; requires shared deterministic evaluator API |
| F1 remaining wall | Proposed nullable; exclude until verified |
| F2 raw histories/Riichi/melds | Proposed; requires fixed encoders |
| F3C dealer/round/honba/kyotaku | Implemented in `f3c-4.0.0` |
| Four scores | Implemented actor-relative; accepted Riichi deducts 1,000 and increments kyotaku before later decisions |
| Placements/differences/gaps | Implemented with shared-rank ties and explicit missing-boundary flags |
| All-last | Requires rules-aware extraction and reliability |

Add decision-time scores and minimal rules metadata to the complete extracted
superset before its schema is frozen. Derived placements and gaps need not be
stored redundantly.

## 5. Seven Configurations

| ID | Architecture | Features |
| --- | --- | --- |
| B0 | Published historical lookup | Compatible published categories |
| LR-F1 | Logistic regression | F1 |
| LR-F2 | Logistic regression | F1 + behavioral |
| LR-F3 | Logistic regression | F1 + behavioral + strategic |
| NN-F1 | MLP | F1 |
| NN-F2 | MLP | F1 + behavioral |
| NN-F3 | MLP | F1 + behavioral + strategic |

Controlled comparisons:

- Architecture: LR-F1 vs NN-F1, LR-F2 vs NN-F2, LR-F3 vs NN-F3.
- Behavior: LR-F1 vs LR-F2 and NN-F1 vs NN-F2.
- Strategy: LR-F2 vs LR-F3 and NN-F2 vs NN-F3.
- Historical: B0 versus learned models on B0-compatible test rows.

These are configurations of shared code, not six independent trainers.

### 5.1 Revised feature/model comparison matrix

The completed 1,000-game F2 experiment shows that a 20-slot flattened sequence
adds 742 inputs (870 total) and underperforms F1 at this sample size. Preserve
that result as **F2W (wide sequence)**; do not overwrite or rename its artifacts.

Add a separately versioned **F2C (compact behavior)** proposal to distinguish
whether behavioral information is unhelpful from whether the wide encoding is
data-inefficient.

| Feature ID | Inputs | Approximate width | Status |
| --- | --- | ---: | --- |
| F1 | Approved basic defensive inputs | 128 | Complete on 1,000 and 20,000 games |
| F2W | F1 + 20 chronological tile one-hots, presence, tsumogiri, declaration markers, and two counts | 870 | Complete on 1,000 games |
| F2C | F1 + compact target-river behavioral summaries below | 241 | Trained on 1,000 games |
| F3C | F2C + score, placement, and strategic context | 271 | Trained on 1,000 games |

Proposed F2C behavioral delta:

| Input | Encoding | Reason |
| --- | --- | --- |
| Target tedashi discard histogram | 34 integer counts | Retains tile-specific hand-change behavior without position-wise sparsity |
| Target tsumogiri discard histogram | 34 integer counts | Separates drawn-tile disposal from hand-selected discards |
| Riichi declaration tile | 34-type one-hot | Direct, interpretable declaration evidence for LR and MLP |
| Target discard count | Scaled integer | River length and progression |
| Pre-Riichi discard count | Scaled integer | Length of observable pre-Riichi behavior |
| Target discards since Riichi | Scaled integer | Post-Riichi progression |
| Last-six suit/honor counts | Four integers | Recent discard composition |
| Last-six terminal/honor count | Integer | Recent outside-tile tendency |
| Last-six tsumogiri count | One integer | Recent hand-change behavior; tedashi is derivable from window length |
| Last-six repeated-type count | Integer | Local repetition signal |
| Consecutive tsumogiri run | Integer | Compact post-Riichi timing/behavior signal |

Do not add both a total target-discard histogram and the two tedashi/tsumogiri
histograms: the total is their exact sum. Red-discard, called-discard,
Dora-at-discard, and ankan features remain separate optional ablations rather
than silently entering F2C.

Each feature set is evaluated with both model families:

| Experiment ID | Model | Feature set | 1,000-game status |
| --- | --- | --- | --- |
| LR-F1 | Logistic regression | F1 | Complete |
| MLP-F1 | 64-32 MLP | F1 | Complete |
| LR-F2W | Logistic regression | F2W | Complete |
| MLP-F2W | 64-32 MLP | F2W | Complete |
| LR-F2C | Logistic regression | F2C | Complete |
| MLP-F2C | 64-32 MLP | F2C | Complete |

### 5.2 Hyperparameter comparison policy

The primary comparison holds the model family, candidate rows, labels, splits,
seed schedule, preprocessing rules, and search grid constant. Each
model/feature pair selects its own hyperparameters using validation log loss.
Different selected hyperparameters are expected because input dimension and
optimization geometry differ; they are not a fairness violation.

For every feature set, use the same MLP grid unless a separately named study
changes it:

```text
learning_rate: 1e-4, 3e-4, 1e-3
weight_decay: 0, 1e-5, 1e-4
dropout: 0, 0.1
architecture: 64 -> 32 -> 1
early-stopping metric: validation log loss
```

Use the same LR `C` grid `0.01, 0.1, 1, 10`. A trial that reaches the solver's
iteration limit is recorded as non-converged. Before a formal comparison,
either raise the limit until convergence or include convergence status in the
results table; do not silently treat a capped fit as fully optimized.

An optional **common-hyperparameter sensitivity** may train F1, F2W, and F2C
with one shared MLP configuration. This is secondary only: it measures
sensitivity to fixed optimization settings, while the primary tuned comparison
measures the best validated result for each input set.

### 5.3 Required planned outputs

Write one machine-readable row per experiment and seed with these fields:

```text
experiment_id, feature_set, feature_count, model_family, model_architecture,
dataset_version, train_games, validation_games, test_games,
train_rows, validation_rows, test_rows, split_seed, training_seed,
search_grid_id, selected_hyperparameters, convergence_status,
validation_log_loss, test_log_loss, test_brier, test_roc_auc, test_pr_auc,
test_ece_10, safe_selection_rate, dangerous_selections, decisions,
non_genbutsu_log_loss, no_genbutsu_decision_log_loss,
microseconds_per_candidate, fit_seconds, artifact_path
```

Produce three human-readable tables:

1. **Absolute results:** all test metrics for LR/MLP × F1/F2W/F2C.
2. **Feature deltas:** F2W−F1 and F2C−F1 within the same model family. Report
   negative deltas as improvements only for lower-is-better metrics.
3. **Architecture deltas:** MLP−LR within each identical feature set.

Hyperparameters and validation metrics appear in the selection table, not as
test-set tuning criteria. Test metrics are read only after selection and are
never used to choose between F2W and F2C.

### 5.4 Completed 1,000-game results

All rows use the same 700/150/150 game split and 135,657-row locked test split.

| Experiment | Features | Selected setting | Test log loss ↓ | Brier ↓ | ROC-AUC ↑ | PR-AUC ↑ | Safe selection ↑ |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| LR-F1 | 128 | `C=10.0` | **0.244920** | **0.068596** | **0.729481** | **0.164842** | 0.992215 |
| MLP-F1 | 128 | `lr=1e-4, wd=0, dropout=0.1` | **0.246916** | **0.068912** | **0.722425** | **0.157413** | 0.992285 |
| LR-F2W | 870 | `C=0.01` | 0.246843 | 0.068847 | 0.722455 | 0.159582 | 0.992285 |
| MLP-F2W | 870 | `lr=3e-4, wd=1e-4, dropout=0.1` | 0.247729 | 0.069027 | 0.720347 | 0.156551 | 0.991931 |
| LR-F2C | 241 | `C=10` | 0.245270 | 0.068646 | 0.727594 | 0.163914 | 0.992285 |
| MLP-F2C | 241 | `lr=1e-4, wd=0, dropout=0.1` | 0.246705 | 0.068812 | 0.724550 | 0.160324 | 0.992427 |

Result: F2W did not improve over F1 for either model on the 1,000-game pilot.
This rejects the current wide representation at this sample size. F2C improves
all four primary metrics over MLP-F1, but LR-F1 remains the strongest
1,000-game model overall. The compact MLP gain is a single-seed pilot result
and requires repeated seeds or a larger controlled run before a research claim.

## 6. Dataset and Versioning Requirements

Persist:

- Dataset, feature-schema, and label versions.
- Source identifier/revision where available.
- Canonical game hash and split-manifest version.
- Deduplication policy and split seed.
- Extractor code revision.
- Ruleset assumptions and reliability exclusions.
- Counts by game, round, decision, candidate, target, label, and split.

### 6.1 Exact game split specification

Deduplicate before any split or feature computation:

1. Canonicalize each complete game's ordered MJAI events.
2. Compute `game_hash = SHA256(canonical_events)`.
3. Retain one deterministic source occurrence per unique `game_hash` and report
   all removed duplicate IDs.
4. Compute a seeded ordering key
   `split_key = SHA256("<split_seed>:<game_hash>")`.
5. Sort unique games by `(split_key, game_hash)`.
6. For `N` games, assign the first `floor(0.70*N)` to training, the next
   `floor(0.15*N)` to validation, and the remainder to testing.
7. Persist the resulting manifest and never recompute it for an experiment
   family. Corpus growth creates a new manifest version rather than silently
   moving old games between splits.

For tiny smoke-test corpora, require at least one game in every split or use an
explicit fixture manifest. The production/default ratios remain 70/15/15.

The manifest has one row per unique game:

| Column | Meaning |
| --- | --- |
| `game_id` | Retained source ID |
| `game_hash` | Deduplication identity |
| `split_key` | Seeded deterministic ordering key |
| `split` | `train`, `validation`, or `test` |
| `split_seed` | Seed used for this manifest |
| `manifest_version` | Immutable manifest identifier |

Every round, decision, candidate, and target derived from a game inherits that
game's split. No sample-level random splitting is permitted.

### 6.2 Canonical rows and labels

Feature extraction writes one canonical row set per split. Each row has a
stable `row_id` derived from game hash, round, event/decision, actor, target,
and physical candidate. The same row contains the single approved legal-Ron
label and the complete observable F1-F3 source superset.

All configurations use identical row IDs and labels. Preserve natural class
frequencies in validation/test and preferably training. Any training-only
weighting or sampling is an explicit sensitivity configuration, never a new
validation/test dataset.

### 6.3 Computing F1, F2, and F3 for every split

Do not independently calculate Mahjong features three times. Compute the
canonical observable fields once, then materialize three reusable numerical
blocks:

- **Basic block:** all encoded F1 features.
- **Behavioral delta block:** only the additional F2 features.
- **Strategic delta block:** only the additional F3 features.

The model views are exact concatenations:

```text
F1 = Basic
F2 = Basic + BehavioralDelta
F3 = Basic + BehavioralDelta + StrategicDelta
```

Use this procedure:

1. Read training rows only and fit numeric scaling, missing-value policy, and
   variance decisions for all three blocks. Mahjong-domain categorical
   vocabularies (tile types, suits, winds, meld types) are fixed in code rather
   than learned from validation/test.
2. Freeze one versioned preprocessing bundle containing block definitions,
   training statistics, output feature names/order, and hashes.
3. Transform the training split and write the three aligned blocks.
4. Apply the same frozen bundle unchanged to validation and write its three
   aligned blocks.
5. Apply it unchanged to test and write its three aligned blocks.
6. Verify for every split that all blocks have the same ordered `row_id`s,
   labels, row count, and decision grouping hash.

Shared F1 columns therefore have byte-identical definitions in F1, F2, and F3;
shared F2 columns are identical in F2 and F3. LR and MLP receive the same
encoded model view for a given feature set.

### 6.4 Processed data layout

```text
<processed>/<dataset_version>/
|-- manifest.parquet
|-- dataset_metadata.json
|-- raw_features/
|   |-- train/part-*.parquet
|   |-- validation/part-*.parquet
|   `-- test/part-*.parquet
`-- encoded/<preprocessing_version>/
    |-- preprocessing.json
    |-- feature_names/
    |   |-- basic.json
    |   |-- behavioral_delta.json
    |   `-- strategic_delta.json
    |-- train/
    |   |-- ids_labels.parquet
    |   |-- basic-*.npz
    |   |-- behavioral_delta-*.npz
    |   `-- strategic_delta-*.npz
    |-- validation/
    |   `-- ...same aligned blocks...
    `-- test/
        `-- ...same aligned blocks...
```

The proposed numerical block format is sharded SciPy CSR `.npz` because the
fixed discard/meld one-hots are sparse and scikit-learn already depends on
SciPy. Each shard has a corresponding ordered row range in `ids_labels`. The
MLP loader densifies only the current batch. If profiling shows dense blocks
are smaller/faster, changing the physical encoding is allowed without changing
the logical feature or split versions.

Do not store separate duplicated `F1`, `F2`, and `F3` matrices. Loaders compose
the blocks according to the feature manifest. This reduces storage while still
precomputing all three views for train, validation, and test.

### 6.5 Leakage prevention

- Select inputs from an observable allowlist, never by dropping a hidden-field
  blacklist.
- Exclude the nested label struct except the target label.
- Exclude actual-discard and candidate-was-actual audit fields.
- Fit vocabulary, variance filtering, imputation, scaling, and calibration
  without test data.
- Derive strategy from decision-time scores only.
- Never use final placement, result, ura Dora, future Dora/calls/discards, or
  opponent concealed tiles.
- Serialize the fitted preprocessor and reuse it unchanged at inference.

### 6.6 Batch access

Read Parquet in selected-column record batches. Preserve row and decision IDs
for regrouping. Use sparse matrices for LR and convert only current MLP batches
to dense GPU tensors. Do not load the full dataset into 16 GB RAM.

## 7. Shared Encoding and Preprocessing

Define F1/F2/F3 in one versioned registry. F2 programmatically extends F1 and F3
extends F2; tests assert strict cumulative relationships. The same ordered
encoded layout is used by LR and MLP for a feature set and its hash is stored
with each artifact.

- One-hot low-cardinality categories and tile identities.
- Encode Booleans as 0/1.
- Use explicit applicability/missing flags where absence is meaningful.
- Remove training-constant columns with a fitted variance filter.
- Standardize broad numeric features using training-only mean/std.
- Leave Booleans and one-hots unscaled.
- Persist clipping bounds and all fitted statistics.
- Never encode game/player IDs.

### LR interaction block

Plain LR cannot learn the MLP's interactions, but adding LR-only interaction
columns to the seven primary configurations would mean LR and MLP no longer
receive identical inputs. Therefore, the primary LR-F1/F2/F3 configurations
use exactly the same main-effect views as NN-F1/F2/F3.

A secondary, explicitly named LR interaction sensitivity experiment may add:

- Candidate rank × Suji status.
- Candidate identity × visible count.
- Candidate rank × Kabe-eliminated count.

Avoid broad polynomial expansion. If run, name these models LRi-F1/F2/F3 and
do not substitute them for the seven primary configurations. Select the
interaction policy using training/validation data only.

## 8. Models and Training

### 8.1 Logistic regression

Proposed primary model:

- Binary logistic regression with L2 regularization.
- Sparse-compatible solver such as `saga`, subject to data profiling.
- No class weighting in the primary calibrated-probability experiment.
- Choose `C` on validation Brier/log loss from `{0.01, 0.1, 1, 10}`.
- Record convergence, iterations, wall time, and memory.

Explainability:

- Store standardized coefficients and intercept.
- Map coefficients to ordered feature names.
- Compute per-prediction signed log-odds contributions `x_j * beta_j`.
- Group one-hot/slot coefficients into logical feature groups.
- Do not interpret correlated coefficients causally.

If full-data LR cannot fit within memory, an incremental logistic-loss estimator
is a documented plan deviation requiring approval.

### 8.2 Neural network

Use one architecture across F1/F2/F3:

```text
input
Linear(input_dim, 64) -> ReLU -> optional Dropout
Linear(64, 32)        -> ReLU -> optional Dropout
Linear(32, 1)         -> logit
```

Proposed configuration:

| Setting | Proposal |
| --- | --- |
| Loss | Unweighted BCEWithLogitsLoss |
| Optimizer | AdamW |
| Learning rate | Validate 1e-4, 3e-4, 1e-3; initial candidate 3e-4 |
| Weight decay | Validate 0, 1e-5, 1e-4 |
| Batch size | Start 2,048; profile 1,024-8,192 on RTX 4060 |
| Epoch cap | 50 |
| Early stopping | Validation log loss, patience 5, restore best |
| Dropout | Validate 0 versus 0.1 |
| Mixed precision | Allowed after numerical-parity test |

Use the same small search budget across feature sets. A larger MLP search would
confound the architecture comparison.

### 8.3 Calibration

Save raw logits/probabilities. Fit one common validation-only calibration family
for all learned models. Initial recommendation: temperature scaling on logits,
because it is compact and applies to LR and MLP.

Report raw and calibrated Brier/log loss/calibration. Use the predeclared
calibrated probability for main probability and safe-selection tables. Never
select calibration on test results.

### 8.4 Seeds

Use three training seeds for pilots and five for final MLP results, with one
fixed game split. Deterministic LR may produce identical runs; report that
rather than adding artificial variation.

## 9. Historical Baseline B0

The current evaluator contains transparent Houou priors plus repository-authored
interpolation/multipliers. It is not automatically a strictly published,
target-compatible baseline.

Before comparison:

- Verify whether each source value estimates Riichi-conditional danger,
  tenpai-conditional danger, or observed deal-in frequency.
- Map only supported categories.
- Document unsupported or overlapping categories.
- Never invent missing percentages.
- Evaluate on the intersection of rows with defined compatible predictions.
- Report coverage and exclusion reasons.

If the existing heuristic cannot be traced entirely to the publication, separate:

- **B0-P:** strict published lookup used for formal comparison.
- **B0-H:** extended repository heuristic reported separately.

## 10. Evaluation

Follow `metrics.md`:

- Brier score (primary probability metric).
- Log loss.
- ROC-AUC.
- PR-AUC (primary imbalance-sensitive metric).
- Calibration curve, slope/intercept, and predeclared-bin ECE.
- Safe discard selection rate (primary practical metric).
- Candidate and grouped-decision inference latency.
- Training time and peak memory where available.

Report on:

1. All eligible candidates.
2. Non-Genbutsu candidates.
3. Decisions with no available Genbutsu.

For designated override results, force Genbutsu probability to zero identically
for all learned models and B0. Also report raw metrics diagnostically. Safe
selection uses deterministic shared tie-breaking and never the historical
actual discard.

Use identical test rows, paired complete-game bootstrap confidence intervals,
and mean/std across seeds. Do not claim superiority when the paired interval is
compatible with no improvement.

LR coefficient contributions are the initial required explainability output.
Defer SHAP until predictive results are locked; it is optional, expensive, and
adds a dependency.

## 11. Minimal File Structure

```text
Mortal/mahjong-commentator/training/
|-- __init__.py
|-- extract_defense_features.py
|-- train_lr.py
|-- train_nn.py
|-- run_experiment.py                 # optional shared runner
|-- feature_extraction/               # defined by extraction plan
|   `-- ...
|-- modeling/
|   |-- __init__.py
|   |-- feature_sets.py               # F1/F2/F3 manifests
|   |-- preprocessing.py
|   |-- data.py                       # Parquet batch readers
|   |-- models.py                     # LR/MLP constructors
|   |-- train.py                      # shared lifecycle
|   |-- calibration.py
|   |-- baseline.py
|   |-- evaluate.py
|   `-- artifacts.py
|-- configs/                          # small resolved experiment configs
`-- artifacts/                       # ignored generated outputs
    |-- checkpoints/
    `-- results/
```

CLI wrappers only parse arguments and call shared modules:

```bash
python training/train_lr.py --features F1
python training/train_lr.py --features F2
python training/train_lr.py --features F3
python training/train_nn.py --features F1
python training/train_nn.py --features F2
python training/train_nn.py --features F3
```

Avoid a configuration framework solely for six runs.

Each run stores resolved configuration, preprocessor, ordered feature names,
model, calibrator, validation/test predictions, metrics, and timings. Run
identity includes model family, feature set/version, dataset/schema/label
version, split seed, training seed, and configuration hash.

## 12. Dependencies

Minimize additions:

- Reuse `mahjong==2.0.0` and existing evaluator logic.
- `pyarrow` for approved Parquet extraction and batches.
- `numpy` for arrays.
- `scikit-learn` for preprocessing, LR, and classical metrics.
- `torch` for the MLP and RTX 4060.

Do not add SHAP initially. Pin versions and record them with run metadata after
implementation approval.

## 13. Hardware and Scale-Up Plan

Exact time cannot be estimated before row count and encoded width are measured.
For RTX 4060 and 16 GB RAM:

1. Fixture smoke test: tens of games, one batch, checkpoint, predictions, all
   metrics.
2. Small end-to-end run: 100-1,000 games, validate balance, width, memory,
   convergence, and calibration.
3. Medium pilot: about 10,000 games, profile throughput and choose batch size.
4. Full experiment: fixed larger training set with unchanged validation/test.

Use Parquet batches, sparse LR matrices, current-batch GPU tensors, conservative
workers, and streamed prediction output. Report preprocessing, fitting,
calibration, and inference times separately.

## 14. Implementation Milestones

No implementation begins until this plan and the extraction plan are approved.

- [x] Review existing research, metrics, and extraction design.
- [x] Document the F1/F2/F3 controlled experiment.
- [x] Receive approval for F1 extraction and 1,000-game F1 pilot.
- [x] Complete F1 feature extraction and maintain `implementation_progress.md`.
- [x] Add decision-time scores and round metadata needed by F3C.
- [x] Produce and manually validate small and 1,000-game versioned datasets.
- [ ] Freeze schema, label version, and game split manifest.
- [ ] Profile discard-history length and approve slot count.
- [ ] Implement/test cumulative feature manifests.
- [x] Implement train-only F1 preprocessing and serialization.
- [x] Implement F1 batch readers with stable row/decision identity.
- [ ] Implement B0 mapping and coverage reporting.
- [ ] Implement LR and contribution export.
- [x] Implement shared F1 MLP training.
- [x] Implement validation-only temperature calibration.
- [ ] Implement metrics, subsets, override, latency, and game bootstrap.
- [x] Validate fixture and 1,000-game end-to-end runs.
- [x] Run equal-budget F1 hyperparameter selection without test access.
- [ ] Lock configurations and run repeated-seed final experiments.
- [ ] Produce comparison tables/plots and update persistent documentation.

## 15. Known Limitations

- Riichi-conditional conclusions do not automatically generalize to Damaten or
  open tenpai.
- Candidate rows are correlated; game splits/bootstrap address leakage and
  uncertainty but not all training dependence.
- Rare positives make PR-AUC, calibration, and safe selection essential.
- Flattened F2 histories are wide and not claimed to be the optimal sequence
  model.
- Fixed history truncation can lose early behavior; raw histories and overflow
  reporting mitigate this.
- Placement/all-last require exact platform rules.
- Scores may capture Houou population strategy rather than universal danger.
- Published lookup targets/categories may be incompatible; restrict and report
  coverage.
- The current heuristic must not be misrepresented as purely published.
- Genbutsu can dominate easy negatives; required subsets prevent masking.
- Hyperparameter budget and preprocessing may favor an architecture, so they
  must be controlled.
- Coefficients and SHAP describe model behavior, not causality.
- Runtime estimates remain unknown until data dimensions are measured.

## 16. Unresolved Decisions Requiring Approval

1. **Location:** Keep this plan at
   `Mortal/datasets/danger/model_experiment_plan.md` beside the other research plans,
   while executable code lives in `mahjong-commentator/training`?  
   **Recommendation:** yes.

2. **F2 length:** Approve 24 chronological discard slots provisionally, subject
   to corpus profiling before schema freeze?  
   **Recommendation:** yes; increase if meaningful overflow occurs.

3. **Recent summaries:** Include the six-discard summaries in F2 as well as
   fixed slots?  
   **Recommendation:** yes, identically for LR and MLP.

4. **LR interactions:** Keep the seven primary LR/MLP comparisons on identical
   main-effect inputs and evaluate rank×Suji, tile×visibility, and rank×Kabe
   only as optional LRi sensitivity configurations?  
   **Recommendation:** yes; this avoids confounding architecture with inputs.

5. **F3 scores:** Use four actor-relative scores, target-minus-actor, placements,
   and adjacent gaps without duplicate actor/target score scalars?  
   **Recommendation:** yes.

6. **All-last:** Exclude it until rules-aware extraction marks it reliable?  
   **Recommendation:** yes.

7. **Calibration:** Use validation-fitted temperature scaling for both model
   families and report raw/calibrated results?  
   **Recommendation:** yes.

8. **Imbalance:** Preserve natural frequency with unweighted primary loss and
   make class weighting a calibrated sensitivity analysis?  
   **Recommendation:** yes.

9. **Baseline:** Separate strict published B0-P from extended heuristic B0-H if
   the existing evaluator is not entirely source-mappable?  
   **Recommendation:** yes.

10. **Seeds:** Use three pilot and five final MLP seeds with one fixed game
    split?  
    **Recommendation:** yes.

11. **SHAP:** Defer SHAP/dependency until predictive experiments are complete?  
    **Recommendation:** yes; LR contributions come first.

12. **Extractor schema:** Add decision-time scores and minimal rules metadata to
    the extracted superset before implementation?  
    **Recommendation:** yes.

Approval of this document authorizes planning decisions only unless
implementation is explicitly approved. After implementation approval, first
create `implementation_progress.md`, record resolved decisions, and then follow
the approved milestones.
