# Defensive F1/F2/F3C Data Pipeline

Last updated: 2026-11-29  
Implementation versions: audit `f1-1.0.0`, model-ready `f1v2-2.1.0`, behavioral `f2-3.0.0`/`f2c-3.1.0`, strategic `f3c-4.0.0`

This document explains which file calls which function, what data crosses each
boundary, and where outputs are written. It describes the implemented F1
accepted-Riichi extraction, F1v2 model training, and the audited primary F2
behavioral extraction/training, F3C strategic extraction/training, and the
controlled LightGBM comparison.

Additional controlled tree-model experiments use
`training/train_tree_models.py`. XGBoost, CatBoost, and Random Forest consume
the same cached F1/F2C/F3C matrices, validation splits, calibration procedure,
and locked-test evaluator. CatBoost runs from the project-local Python 3.12
`.venv-trees` because its Windows package does not support Python 3.14.

## 1. High-Level Flow

```text
Hugging Face Houou dataset
        |
        | Mortal/datasets/main.py
        | main() -> save_raw_games()
        v
Mortal/datasets/raw/*.jsonl
        |
        | training/extract_defense_features.py
        | main() -> extract_f1_dataset()
        v
build_manifest() -> complete-game deduplication and split
        |
        v
FullInformationReplay.apply(event)
        |
        | before every eligible dahai
        v
decision snapshot
        |
        +---------------- observable ----------------+
        |                                             |
        | build_f1_row()                              |
        |   -> extract_defense_evidence()             |
        |   -> visible_tile_counts()                  |
        |   -> dora_from_indicator()                  |
        |                                             |
        +---------------- privileged -----------------+
        |                                             |
        | structural_waits()                         |
        | permanent_furiten()                        |
        | tracked Riichi furiten                     |
        |                                             |
        +---------------------+-----------------------+
                              |
                              v
                     typed F1 row + label
                              |
                              | PartitionWriter
                              v
train/validation/test Parquet partitions
```

### 1.1 Report-ready explanation of the 20K experiment

#### What “20,000 games” means

The downloader saves **20,000 complete game logs**, one MJAI JSONL file per
game. A game contains all of its rounds (`start_kyoku` through each round end),
not only one round and not only one turn. `FullInformationReplay` resets the
round state at every `start_kyoku` and continues through every round in the
game. Therefore, all valid rounds are replayed; rounds containing eligible
accepted-Riichi decisions contribute rows.

The split unit is the **complete game**, using seed 17:

| Split | Complete games | Candidate-target rows |
| --- | ---: | ---: |
| Training | 14,000 | 12,810,918 |
| Validation | 3,000 | 2,747,881 |
| Locked test | 3,000 | 2,742,497 |
| Total | 20,000 | 18,301,296 |

All rounds and decisions from one game remain in exactly one split. A round or
turn from a test game can never appear in training. This prevents leakage from
the same players' hands, round history, or adjacent turns across partitions.

The **corpus and split sizes are defined in games**, while model optimization
operates on the resulting **candidate-target rows**. Thus “14,000 training
games” becomes 12,810,918 supervised training examples; it does not mean only
14,000 turns or 14,000 rows.

#### Exactly which Riichi situations are selected

The replay inspects every discard (`dahai`) decision in every round. It emits
no row unless at least one *other* player has reached `reach_accepted`. Once an
opponent's Riichi is accepted, every later legal discard decision by another
player in that round is eligible until the round ends. This is **not limited to
the Riichi declaration turn**.

At each eligible decision, the extractor expands the snapshot as:

```text
every legal candidate discard in the actor's current hand
    x every accepted-Riichi opponent other than the actor
    = candidate-target training rows
```

For example, a decision with 11 distinct legal candidate tiles against two
Riichi opponents creates 22 rows. The label is 1 when that particular target
could legally Ron that particular candidate at that moment; otherwise it is 0.
The historical tile actually discarded is not a model input. The task is
therefore conditional danger prediction:

```text
P(target can legally Ron candidate | target has accepted Riichi,
  observable decision-time state)
```

Non-Riichi opponents are excluded from this Stage-1 dataset. A game or round
with no accepted-Riichi situation contributes zero rows but remains part of
the game-level manifest and split accounting.

#### Reproducible extraction and training commands

From `Mortal/mahjong-commentator`, extraction of the three aligned 20K feature
sets is:

```powershell
.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_20000 --output ..\datasets\processed\f1v2_20000 `
  --seed 17 --feature-set F1v2 --workers 12

.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_20000 --output ..\datasets\processed\f2c_20000 `
  --seed 17 --feature-set F2C --workers 12

.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_20000 --output ..\datasets\processed\f3c_20000 `
  --seed 17 --feature-set F3C --workers 12
```

Using the same raw directory, seed, and complete-game splitting algorithm makes
F1v2, F2C, and F3C contain identical rows and labels. Only their observable
input columns differ. Alignment was verified by ordered row ID, decision ID,
and label across all three splits.

The selected CAT-F3C training consumes the encoded F3C matrices and uses the
configuration chosen in the earlier 1,000-game screening:

```powershell
.venv\Scripts\python.exe training\train_tree_models.py `
  --family catboost --feature-set F3C `
  --encoded-cache training\artifacts\encoded_f3c_20000_seed17 `
  --preprocessing training\artifacts\nn_f3c_20000_seed17\preprocessing.json `
  --output training\artifacts\cat_f3c_20000_seed17 `
  --seed 17 --threads -1 --use-screened-config
```

Training fits on the training rows. Validation rows select early stopping and
fit probability temperature calibration. The test rows remain locked until
the final metrics are calculated. Final outputs are:

| Output | Meaning |
| --- | --- |
| `catboost.joblib` | Trained CAT-F3C model |
| `results.json` | Configuration, validation selection, final test metrics, subsets, and timings |
| `test_predictions.npz` | Locked-test row IDs, decision IDs, labels, and raw logits |
| `datasets/danger/model_metrics.md` | Human-readable comparison and executive conclusions |
| `datasets/danger/implementation_progress.md` | Persistent implementation and experiment history |

The final CAT-F3C test result is log loss 0.240590, Brier 0.067652,
ROC-AUC 0.742708, PR-AUC 0.172780, ECE-10 0.000921, and safe-selection rate
0.992995. Section 11 of `datasets/danger/model_metrics.md` compares it with the
existing CLI Houou heuristic on the identical 3,000 test games.

For log loss, each output percentage is compared with its row's legal-Ron
label (1 or 0), and the losses are averaged across all 2,742,497 test rows.
This calculation, examples, and the distinction from actual historical
deal-in are documented in Section 4.2.1 of `datasets/danger/metrics.md`.

## 2. Stage A — Download and Save Raw Games

### Entry point

File:

```text
Mortal/datasets/main.py
```

Command:

```powershell
cd Mortal\datasets
..\mahjong-commentator\.venv\Scripts\python.exe main.py \
  --output-dir raw_new \
  --max-games 10
```

### Call chain

```text
main()
  |
  +-- validates --max-games
  |
  +-- save_raw_games(output_dir, max_games, dataset_name)
        |
        +-- datasets.load_dataset(..., streaming=True)
        +-- _safe_name(game_id)
        +-- validates every event line with json.loads()
        +-- writes one complete <game>.jsonl
        +-- writes download_manifest.jsonl
        +-- writes download_metadata.json
```

### Functions

| Function | File | Responsibility |
| --- | --- | --- |
| `main()` | `Mortal/datasets/main.py` | Parse downloader CLI arguments |
| `save_raw_games()` | Same file | Stream games and persist complete raw MJAI event logs |
| `_safe_name()` | Same file | Convert the source game ID into a safe filename |

### Outputs

```text
Mortal/datasets/raw_new/
|-- <game-id-1>.jsonl
|-- <game-id-2>.jsonl
|-- ...
|-- download_manifest.jsonl
`-- download_metadata.json
```

Each game file contains its original ordered MJAI events, one JSON object per
line. The manifest maps the original source game ID to its local filename.

The downloader refuses to write into a directory already containing game JSONL
files. This prevents accidentally mixing two downloads.

## 3. Stage B — Start F1 Extraction

### Entry point

File:

```text
Mortal/mahjong-commentator/training/extract_defense_features.py
```

Command:

```powershell
cd Mortal\mahjong-commentator
.venv\Scripts\python.exe training\extract_defense_features.py \
  --input ..\datasets\raw_new \
  --output ..\datasets\processed\f1_new \
  --seed 17
```

### Call chain

```text
training/extract_defense_features.py::main()
  |
  +-- parses --input, --output, --seed, --batch-rows
  |
  `-- feature_extraction/pipeline.py::extract_f1_dataset()
```

The CLI contains no Mahjong rules. It only validates arguments, invokes the
pipeline, and prints the extraction summary.

## 4. Stage C — Build the Complete-Game Manifest

Files:

```text
training/feature_extraction/pipeline.py
training/feature_extraction/split.py
```

Call chain:

```text
extract_f1_dataset()
  |
  `-- build_manifest(input_dir, seed)
        |
        +-- load_events(path)
        +-- canonical_hash(events)
        +-- remove duplicate game hashes
        +-- calculate SHA256(seed:game_hash) split keys
        +-- sort complete games
        `-- assign 70% train / 15% validation / remainder test
```

### Functions

| Function/class | File | Responsibility |
| --- | --- | --- |
| `load_events()` | `split.py` | Parse one complete raw MJAI JSONL game |
| `canonical_hash()` | `split.py` | Hash canonical ordered event content |
| `build_manifest()` | `split.py` | Deduplicate and assign complete games to splits |
| `GameRecord` | `split.py` | Immutable game ID/path/hash/split record |

Every round and candidate produced from a game inherits the game's split. There
is no sample-level random split.

The resulting manifest is written to:

```text
<output>/manifest.parquet
```

## 5. Stage D — Replay Each Game

File:

```text
training/feature_extraction/state.py
```

The pipeline creates one `FullInformationReplay` per game:

```text
replay = FullInformationReplay()

for event in load_events(game.path):
    decision = replay.apply(event)
```

### Main classes

| Class | Responsibility |
| --- | --- |
| `PlayerState` | One player's concealed hand, river, melds, draw, Riichi and furiten state |
| `FullInformationReplay` | Four-player chronological state reconstruction |
| `ReplayError` | Marks malformed or unsupported games as invalid |

### Event dispatch inside `FullInformationReplay.apply()`

| MJAI event | State action |
| --- | --- |
| `start_kyoku` | Calls `_start_round()`; resets four hands, rivers, melds, Dora and Riichi |
| `tsumo` | Adds the exact physical tile to the actor's concealed hand |
| `reach` | Marks declaration pending |
| `dahai` | Creates a pre-discard snapshot, then applies the actual discard |
| `reach_accepted` | Marks the player as an eligible Riichi target |
| `chi`, `pon` | Removes consumed tiles, records open meld and Kuikae restrictions |
| `daiminkan`, `ankan`, `kakan` | Updates concealed hand, meld and public visibility |
| `dora` | Adds the newly revealed Dora indicator |

### Important replay methods

| Method | Purpose |
| --- | --- |
| `legal_candidates(actor)` | Generate distinct legal physical candidates, including Riichi tsumogiri and Kuikae |
| `public_decision(actor)` | Create the observable state passed to F1 feature extraction |
| `privileged_target(target)` | Create hidden state used only for labels |
| `structural_waits(target)` | Enumerate normalized tiles completing the hidden target hand |
| `permanent_furiten(target)` | Check whether any current wait occurs in the target river |
| `_record_passes(actor, tile)` | Track post-Riichi safe tiles and persistent Riichi furiten |
| `_validate_inventory()` | Reject impossible more-than-four-copy states |
| `seat_wind(player)` | Derive the target seat wind for Yakuhai |

## 6. Exactly When a Sample Is Created

A snapshot is created immediately before applying every `dahai`, but rows are
emitted only when `decision["targets"]` is non-empty.

A target is included when:

```text
target != actor
and target.riichi_accepted is True
```

For each eligible decision:

```text
for candidate in decision["candidates"]:
    for target in decision["targets"]:
        build_f1_row(...)
```

Therefore the current unit of data is:

```text
one complete game
x one round
x one eligible discard decision
x one legal physical candidate
x one accepted-Riichi target opponent
```

The extractor captures every consecutive eligible discard decision. It does not
produce rows before any opponent has accepted Riichi, and it does not currently
target non-Riichi opponents.

## 7. Stage E — Shared Observable Defense Evidence

File:

```text
Mortal/mahjong-commentator/evaluator/defend.py
```

Call chain:

```text
build_f1_row()
  |
  `-- extract_defense_evidence(public_decision, candidate)
        |
        +-- normalize_tile()
        +-- visible_tile_counts()
        +-- enumerate_sequence_wait_patterns()
        +-- Genbutsu against each opponent
        +-- directional/full/partial Suji
        +-- 18 Suji-line states
        +-- Kabe pattern elimination
        `-- One Chance affected patterns
```

### Shared versus heuristic APIs

| Function | Used by | Hidden information? | Produces probabilities? |
| --- | --- | --- | --- |
| `extract_defense_evidence()` | Training and inference | No | No |
| `analyze_defense_candidate()` | Existing inference/commentator | No | Adds the legacy heuristic |
| `_risk_estimate()` | Existing heuristic wrapper only | No | Yes, uncalibrated |

Training calls only `extract_defense_evidence()`. This prevents handcrafted
danger percentages from becoming learned-model inputs.

Supporting evaluator functions:

| Function | Purpose |
| --- | --- |
| `normalize_tile()` | Merge red/ordinary fives structurally |
| `visible_tile_counts()` | Count actor hand plus public information and validate 0-4 |
| `enumerate_sequence_wait_patterns()` | Enumerate Ryanmen/Kanchan/Penchan patterns |

## 8. Stage F — Build One F1 Row

File:

```text
training/feature_extraction/features.py
```

Main function:

```text
build_f1_row(
    replay,
    decision,
    game_id,
    game_hash,
    split,
    candidate,
    target,
)
```

### Internal calls

```text
build_f1_row()
  |
  +-- extract_defense_evidence()
  +-- _target_item()
  +-- _directional_suji()
  +-- _candidate_kind()
  +-- _dora_features()
  |     `-- evaluator/dora.py::dora_from_indicator()
  +-- evaluator/defend.py::visible_tile_counts()
  +-- replay.seat_wind(target)
  `-- combines privileged wait/furiten label
```

### Observable output groups

- Game/round/decision/candidate/target identity.
- Candidate rank, suit, terminal, honor, red, and target-relative Yakuhai.
- Turn and round context required by F1.
- Visible counts[34], actor hand counts[34], and Dora counts[34].
- Genbutsu.
- None/half/full/not-applicable and directional Suji.
- Safe/live Suji lines[18] and remaining live count.
- Ryanmen/Kanchan/Penchan, Kabe, and One Chance counts.
- Dora identity and proximity.

### Privileged labels

The pre-discard privileged snapshot supplies:

- Actual structural tenpai.
- Structural winning tiles.
- Permanent discard furiten.
- Persistent Riichi furiten.

For an accepted-Riichi target:

```text
label_can_ron_candidate = 1
    if candidate_normalized is a structural wait
    and not permanent_furiten
    and not riichi_furiten
else 0
```

Accepted Riichi supplies yaku. This exact shortcut is not used for non-Riichi
opponents.

All hidden fields use the `label_*` prefix. Later model builders must select
observable columns from an allowlist rather than removing hidden columns with a
blacklist.

## 9. Stage G — Schema and Parquet Output

Schema file:

```text
training/feature_extraction/schema.py
```

It exports:

```python
SCHEMA
F1V2_SCHEMA
F2_SCHEMA
F2C_SCHEMA
F3C_SCHEMA
```

The schema fixes field names and Arrow types, including vector lengths:

- `SCHEMA` / `f1-1.0.0` is the broad audit schema.
- `F1V2_SCHEMA` / `f1v2-2.1.0` is the strict model-ready schema containing the
  approved observable inputs, `schema_version`, `split`, `row_id`, `decision_id`, and
  `label_can_ron_candidate`. It excludes candidate/discard audit fields and all
  other privileged labels.
- `F2_SCHEMA` / `f2-3.0.0` contains the exact F1v2 view plus 20 observable
  target-discard slots, target discard count, and target discard cycles since
  Riichi. Each slot has a presence mask, normalized tile index, tsumogiri flag,
  and Riichi-declaration marker. Histories longer than 20 fail rather than
  truncate silently.
- `F2C_SCHEMA` / `f2c-3.1.0` contains F1v2 plus tedashi and tsumogiri tile
  histograms, declaration identity, discard timing counts, and last-six
  summaries. It contains no 20-slot chronological tile block.
- `F3C_SCHEMA` / `f3c-4.0.0` contains F2C plus actor-relative scores,
  actor/target shared-rank placement and tie flags, score difference and
  boundary-aware gaps, actor dealer, kyoku, honba, and kyotaku. It excludes
  unreliable all-last and does not duplicate F1 target-dealer/round-wind data.

- Visible counts: 34.
- Dora counts: 34.
- Actor-hand counts: 34.
- Safe/live Suji lines: 18.

Writer:

```text
training/feature_extraction/pipeline.py::PartitionWriter
```

Call chain:

```text
PartitionWriter.append(split, row)
  |
  +-- buffers rows until --batch-rows
  `-- flush(split)
        |
        +-- pyarrow.Table.from_pylist(rows, schema=SCHEMA)
        `-- pyarrow.parquet.write_table(..., compression="zstd")
```

A game is fully replayed before its rows are appended. If a later event makes
the game invalid, no partial rows from that game are written.

## 10. Processed Output Structure

```text
<output>/
|-- manifest.parquet
|-- extraction_summary.json
|-- duplicates.json
|-- invalid_games.jsonl
|-- train/
|   `-- part-*.parquet
|-- validation/
|   `-- part-*.parquet
`-- test/
    `-- part-*.parquet
```

### File responsibilities

| Output | Contents |
| --- | --- |
| `manifest.parquet` | Complete-game ID/hash/path/split/seed |
| `extraction_summary.json` | Game, row, label, duplicate, and invalid counts |
| `duplicates.json` | Duplicate source files removed before splitting |
| `invalid_games.jsonl` | Game-level error type and reason |
| Split Parquet parts | Typed F1 candidate-target rows |

The extractor refuses to reuse an output directory already containing a
manifest or split partitions.

## 11. Observable/Hidden Boundary

```text
FullInformationReplay
        |
        +-- public_decision() ----------> extract_defense_evidence()
        |                                  |
        |                                  `--> observable F1 columns
        |
        `-- privileged_target() -------> structural waits/furiten
                                           |
                                           `--> label_* columns only
```

`evaluator/defend.py` never receives a concealed opponent hand.
`training/feature_extraction/state.py` is training-only and must not be
imported by live inference.

## 12. Where Non-Riichi Support Would Be Added

Non-Riichi opponents are intentionally not enabled.

Required changes would be:

1. `state.py`: expose all target opponents under a configurable filter and
   track temporary furiten until the target's next draw.
2. A training-only legal-Ron validator: call the existing completed-hand scorer
   with exact round/seat/meld/rules context.
3. `features.py`: stop using “accepted Riichi supplies yaku” for general
   targets and consume scorer-backed Ron legality.
4. `schema.py`: keep the same observable feature namespace but version the
   label definition.
5. `pipeline.py`: add a target-filter configuration and write a new dataset
   version.

Do not label a non-Riichi opponent as safe merely because they did not declare
Riichi or did not actually Ron.

## 13. Tests Covering the Pipeline

| Test file | Coverage |
| --- | --- |
| `tests/test_defense.py` | Existing/shared Suji, Kabe, One Chance, Genbutsu, red normalization, visible counting |
| `tests/test_dataset_downloader.py` | Raw persistence, safe names, manifest, overwrite guard |
| `tests/test_training_f1.py` | Replay, consecutive decisions, positive labels, permanent/Riichi furiten, leakage, deduplication, splits, Parquet vectors |
| `tests/test_parquet_shower.py` | Read-only Parquet viewing, filters, limits, summaries, and column validation |

Run everything:

```powershell
cd Mortal\mahjong-commentator
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Current recorded result: 150 tests passed.

### Reviewing Parquet rows

Use `training/parquet_shower.py` to inspect a file or partition directory
without loading the entire dataset:

```powershell
python training\parquet_shower.py `
  ..\datasets\processed\f1_sample_v1\train `
  --summary --limit 10
```

Show only dangerous candidates:

```powershell
python training\parquet_shower.py `
  ..\datasets\processed\f1_sample_v1\train `
  --label 1 --limit 10
```

Select columns:

```powershell
python training\parquet_shower.py <path> `
  --columns game_id,event_index,candidate,suji_status,label_can_ron_candidate
```

Other filters are `--split`, `--game-id`, and `--row-id`. Use
`--columns all` only when the full 63-column rows are required.

## 14. F2 Behavioral Extraction

`state.py::public_decision()` exposes an immutable pre-decision ordered discard
history containing only public information. `features.py::build_f2_row()` calls
`build_f1_row()` and adds the approved behavioral delta. The same manifest,
row IDs, decision IDs, labels, and split ordering are preserved.

```powershell
cd Mortal\mahjong-commentator
.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_1000 `
  --output ..\datasets\processed\f2_1000 `
  --seed 17 --feature-set F2 --workers 12
```

The completed dataset has 610,669 train rows, 140,846 validation rows, and
135,657 test rows. Its manifest, ordered row IDs, decision IDs, and labels were
verified exactly equal to `f1v2_1000` in every split.

The compact alternative is extracted separately:

```powershell
.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_1000 `
  --output ..\datasets\processed\f2c_1000 `
  --seed 17 --feature-set F2C --workers 12
```

`f2c_1000` has the same split row counts and exact manifest/row/decision/label
alignment as F1v2 and F2W. Its Parquet size is approximately 43.4 MB.

## 15. F3C Strategic Extraction

`state.py::FullInformationReplay.apply()` maintains decision-time public
scores. A `reach_accepted` event deducts 1,000 from its actor and increments
kyotaku before later decisions. `features.py::build_f3c_row()` calls
`build_f2c_row()` and adds only observable strategic context. Ties share a
competition rank and are represented by explicit tie flags.

```powershell
.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw_1000 `
  --output ..\datasets\processed\f3c_1000 `
  --seed 17 --feature-set F3C --workers 12
```

The completed output has 610,669 train, 140,846 validation, and 135,657 test
rows, with zero invalid games. Its split assignments, ordered row IDs,
decision IDs, and labels exactly match F2C.

## 16. Code Navigation Summary

```text
datasets/main.py
  save_raw_games()
    -> datasets/raw/*.jsonl

training/extract_defense_features.py
  main()
    -> training/feature_extraction/pipeline.py
       extract_f1_dataset()
         -> split.py
            build_manifest()
            load_events()
         -> state.py
            FullInformationReplay.apply()
            legal_candidates()
            public_decision()
            privileged_target()
         -> features.py
            build_f1_row()
              -> evaluator/defend.py
                 extract_defense_evidence()
              -> evaluator/dora.py
                 dora_from_indicator()
         -> schema.py
            SCHEMA
            F1V2_SCHEMA
            F2_SCHEMA
            F2C_SCHEMA
            F3C_SCHEMA
         -> pipeline.py
            PartitionWriter
              -> train/validation/test/*.parquet
```

## 16. F1v2 Model Training

Files:

```text
training/train_f1.py
training/modeling/data.py
training/modeling/models.py
training/modeling/evaluate.py
training/run_f1_1000.ps1
```

Call chain:

```text
train_f1.py
  -> load_split() / encode_batch()       # selected F1v2 columns only
  -> Standardizer.fit(train)             # train split only
  -> LogisticRegression validation grid
  -> DangerMLP validation grid           # CUDA when available
  -> fit_temperature(validation logits)
  -> metrics(test)                        # final evaluation only
  -> artifacts + checkpoints + predictions
```

The fixed encoder produces 128 values. Candidate rank/suit, winds, and Suji are
fixed-vocabulary one-hots; Boolean/applicability fields remain 0/1; count-valued
fields use training-only mean and standard deviation. IDs are never encoded.

Run or resume the complete 1,000-game workflow:

```powershell
cd Mortal\mahjong-commentator
powershell -ExecutionPolicy Bypass -File training\run_f1_1000.ps1 -Mode full
```

Each LR/MLP configuration is checkpointed independently. Reusing the same data,
mode, seed, and batch size resumes completed trials. A mismatched run identity is
rejected. Results include calibrated and raw probability metrics, non-Genbutsu
and no-Genbutsu-decision subsets, deterministic Genbutsu override, grouped safe
selection, coefficient export, test predictions, and inference timing.

For larger corpora, encoded split matrices are disk-backed `.npy` arrays under
the artifact directory. Numeric standardization is performed in place in
batches, so raw and standardized multi-gigabyte matrices are never both held in
RAM. Large runs use the float32-compatible SAGA LR solver. The solver and batch
size are included in the run identity.

The 20,000-game unattended command is:

```powershell
powershell -ExecutionPolicy Bypass -File training\run_f1.ps1 -Games 20000
```

If extraction is already running, `wait_and_train_f1.ps1` waits for and
validates its summary before launching the resumable training stage.
