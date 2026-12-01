# Defensive Feature Extraction Implementation Progress

Category: **Danger**

Last updated: 2026-11-27  
Status: **Six model families compared on 1,000 games; F1 LR/MLP 20K complete**

This is the persistent implementation handoff. Read it with
`feature_extraction_plan.md`, `model_experiment_plan.md`,
`training_plan.md`, `metrics.md`, and
`Mortal/mahjong-commentator/training/pipeline.md`.

## Approved Scope

The user approved F1 extraction and the 1,000-game F1 training pilot.

Included:

- Raw complete MJAI persistence under `Mortal/datasets/raw/`.
- Deterministic complete-game deduplication and 70/15/15 splitting.
- Shared observable Suji/Kabe/Genbutsu/One Chance/visibility evidence.
- Training-only full-information replay.
- Accepted-Riichi legal-Ron labels.
- Versioned F1 Parquet partitions.
- Fixed 128-value F1 encoding fitted from training data only.
- Logistic regression and MLP validation search, checkpointing, calibration,
  test evaluation, grouped safe-selection evaluation, and artifacts.
- Focused unit, integration, leakage, and real-data validation.

Still deferred:

- Strict historical baseline, SHAP, game bootstrap, and
  final repeated-seed experiment execution.

## Completed Tasks

- [x] Created this progress document before code implementation.
- [x] Added raw downloader persistence with a safe default of 10 games.
- [x] Added raw download metadata and original game-ID manifest.
- [x] Added shared deterministic defense-evidence API while preserving the
  existing heuristic inference API.
- [x] Added training-only four-player replay and legal discard candidates.
- [x] Added accepted-Riichi structural waits and discard/Riichi-furiten labels.
- [x] Added F1 Arrow schema and batched Zstandard Parquet output.
- [x] Added canonical hashing, duplicate removal, and deterministic game splits.
- [x] Added invalid-game, duplicate, label-count, and extraction summaries.
- [x] Added output-directory guards against stale mixed datasets.
- [x] Added tests and ran the complete commentator suite.
- [x] Downloaded and extracted a real 10-game Houou sample.
- [x] Manually inspected a positive wait row and a Genbutsu-safe row.
- [x] Downloaded 1,000 complete Houou games.
- [x] Extracted strict `f1v2-2.1.0` with hashed decision grouping metadata.
- [x] Added deterministic 128-value encoding and train-only preprocessing.
- [x] Added resumable LR and CUDA MLP hyperparameter searches.
- [x] Added temperature calibration and required candidate/subset metrics.
- [x] Added grouped safe-selection and Genbutsu-override evaluation.
- [x] Completed the 1,000-game full pilot on the RTX 4060.
- [x] Extracted F1v2 from 20,000 games: 12,810,918 training rows,
  2,747,881 validation rows, and 2,742,497 test rows.
- [x] Completed the full 20,000-game LR/MLP search and final test evaluation.
- [x] Audited proposed F2 features against 1,898,541 eligible target-decision
  states before implementation.
- [x] Confirmed accepted-Riichi open meld features are constant/impossible;
  only rare ankan state is eligible for a compact optional encoding.
- [x] Revised the proposed primary F2 delta to 20 ordered discard slots plus
  target discard count and post-Riichi discard-cycle count.
- [x] User approved computing the audited primary F2 on 1,000 games.
- [x] Added cumulative `f2-3.0.0` extraction without optional ablation fields.
- [x] Extracted `datasets/processed/f2_1000` with zero invalid or duplicate
  games: 610,669 train, 140,846 validation, and 135,657 test rows.
- [x] Verified its manifest, ordered row IDs, decision IDs, and labels exactly
  match `f1v2_1000` in every split.
- [x] Verified width-20 histories, declaration markers, and padding masks.
- [x] Ran the complete commentator test suite: 149 tests passed.
- [x] Added cumulative F2 numerical encoding: 128 F1 inputs plus 742
  behavioral inputs (870 total), with training-only scaling for count fields.
- [x] Completed the 1,000-game F2 LR/MLP search, calibration, and locked-test
  evaluation under `training/artifacts/f2_1000_seed17`.
- [x] Re-ran the complete suite after F2 model integration: 149 tests passed.
- [x] Recorded completed LR/MLP × F1/F2W metrics in
  `model_experiment_plan.md` rather than overwriting the pilot history.
- [x] Defined the proposed compact behavioral set F2C, the controlled
  hyperparameter policy, and the required machine-readable and report outputs.
- [x] Created `model_metrics.md` as the dedicated feature/model/hyperparameter
  metrics ledger, including every completed LR and MLP validation trial,
  selected locked-test results, comparison deltas, and artifact locations.
- [x] Renamed the ledger heading to the clearer “Mahjong Defense Model Results,”
  documented why the MLP trains 18 trials per feature set, and added the F1
  1,000-versus-20,000-game LR/MLP comparison with its non-paired-test caveat.
- [x] Documented why categorical tile strings use one-hot encoding rather than
  raw strings or ordinal integer IDs.
- [x] Implemented compact `f2c-3.1.0` extraction and computed it over the same
  1,000-game corpus: 610,669 train, 140,846 validation, and 135,657 test rows.
- [x] Verified exact F1v2 alignment of the F2C manifest, row IDs, decision IDs,
  labels, histogram totals, and recent-window suit totals.
- [x] Ran the complete suite after F2C extraction: 150 tests passed.
- [x] Added the 241-input cumulative F2C numerical encoder and shared
  `--feature-set F2C` training configuration.
- [x] Completed the 1,000-game F2C LR/MLP search and appended every trial plus
  locked-test metrics and comparison deltas to `model_metrics.md`.
- [x] Selected F2C LR `C=10`; test log loss `0.245270`, Brier `0.068646`,
  ROC-AUC `0.727594`, and PR-AUC `0.163914`.
- [x] Selected F2C MLP `lr=1e-4`, `wd=0`, `dropout=0.1`; test log loss
  `0.246705`, Brier `0.068812`, ROC-AUC `0.724550`, and PR-AUC `0.160324`.
- [x] Full suite ran 151 tests; one existing Parquet-viewer teardown initially
  hit a transient Windows file lock, then passed alone. All 16 focused
  training/extraction tests passed.
- [x] Implemented cumulative `f3c-4.0.0` extraction on top of F2C with
  actor-relative decision-time scores, shared-rank placements and tie flags,
  score differences/gaps, actor dealer, kyoku, honba, and kyotaku.
- [x] Updated replay state at `reach_accepted`: deduct 1,000 points from the
  declarer and increment kyotaku before subsequent discard decisions.
- [x] Extracted `datasets/processed/f3c_1000`: 610,669 train, 140,846
  validation, and 135,657 test rows; zero invalid or duplicate games.
- [x] Verified exact F2C split assignment, row ID, decision ID, and label
  alignment, plus placement ranges and nonnegative/missing score-gap semantics.
- [x] Ran the full suite after F3C integration: 152 tests passed.
- [x] Added the 271-input F3C encoder with train-only scaling and the shared
  `--feature-set F3C` training configuration.
- [x] Completed all 4 LR and 18 MLP F3C validation trials, calibration, and
  locked-test evaluation in `training/artifacts/f3c_1000_seed17`.
- [x] Selected LR-F3C `C=10`: test log loss 0.245341, Brier 0.068660,
  ROC-AUC 0.726894, and PR-AUC 0.163980.
- [x] Selected MLP-F3C `lr=1e-4`, `wd=0`, `dropout=0.1`: test log loss
  0.246771, Brier 0.068870, ROC-AUC 0.722965, and PR-AUC 0.159032.
- [x] Ran the final suite after F3C model integration: 153 tests passed.
- [x] Added pinned LightGBM 4.6.0 and resumable `training/train_lightgbm.py`.
- [x] Ran the identical six-setting LightGBM grid on F1, F2C, and F3C with
  validation-only early stopping and calibration on the locked 1,000 games.
- [x] LGBM-F3C achieved test log loss 0.244063 and ROC-AUC 0.733491;
  LGBM-F2C achieved safe-selection rate 0.992568. These remain the best values
  for those metrics after the expanded comparison.
- [x] Created a project-local Python 3.12 environment for CatBoost compatibility
  and pinned XGBoost 3.1.2, CatBoost 1.2.8, and numerical dependencies.
- [x] Added resumable shared XGBoost/CatBoost/Random Forest training and ran
  four validation trials for every family × F1/F2C/F3C combination.
- [x] CAT-F3C achieved the best Brier (0.068494) and PR-AUC (0.168973).
  LGBM-F3C remains best for log loss/ROC-AUC and LGBM-F2C for safe selection.
- [x] Confirmed bounded Random Forest is materially worse and slower; RF-F1 is
  its best variant with test log loss 0.248713.
- [x] Ran the final suite after the expanded tree-model integration: 154 tests
  passed.

## Active 20,000-Game Shortlist Study

Status: **Completed 2026-11-29.**

This study does not replace the 1,000-game results. The 1K corpus was used as
a broad screening experiment across LR, MLP, LightGBM, XGBoost, CatBoost, and
Random Forest and across F1/F2C/F3C. It established which questions justify the
much larger compute and storage cost:

- **LR-F1 20K** is retained as the simple linear/basic-feature reference and is
  already complete.
- **LGBM-F2C 20K** tests whether nonlinear behavioral information generalizes
  at scale without strategic inputs.
- **LGBM-F3C 20K** is the provisional primary model because LGBM-F3C had the
  best 1K locked-test log loss and ROC-AUC.
- **CAT-F3C 20K** is the independent challenger because CAT-F3C had the best
  1K Brier and PR-AUC.

XGBoost is not advanced because it was competitive but won no primary metric.
Random Forest is excluded because it was both worse and slower. The MLP and
F2W are excluded because their 1K results did not justify the much larger
search cost. The 20K study will append separate results; it must not overwrite
the 1K artifacts or conclusions.

The 20K tree runs reuse the configurations selected during the 1K screening
(`LGBM: num_leaves=15, min_child_samples=200`; `CAT: depth=7,
l2_leaf_reg=3`). This is deliberate: the 1K comparison was the broad model and
hyperparameter screening stage. Reopening the full search after choosing the
four-model shortlist would add compute and weaken the separation between model
selection and final scale evaluation. The 20K validation split may still
select the number of boosting iterations through early stopping; the 20K test
split remains evaluation-only.

Planned execution:

- [x] Verify raw 20K input, output capacity, and existing F1 split manifest:
  20,000 unique games, seed 17, 14K/3K/3K games, and 160.7 GiB free.
- [x] Extract aligned `f2c_20000`: 12,810,918 train, 2,747,881 validation,
  2,742,497 test rows; zero invalid/duplicate games.
- [x] Extract aligned `f3c_20000`: 12,810,918 train, 2,747,881 validation,
  2,742,497 test rows; zero invalid/duplicate games.
- [x] Verify F2C manifest assignments, every ordered row ID, decision ID, and
  label exactly match F1 20K in all splits.
- [x] Retain completed LR-F1 20K result as the baseline.
- [x] Add resumable `--use-screened-config` modes to LightGBM and shared tree
  training. Run identity and result metadata record whether the configuration
  came from the 1K screening. Focused modeling suite: 9 tests passed.
- [x] Train LGBM-F2C 20K: locked-test log loss 0.240818.
- [x] Train LGBM-F3C 20K: locked-test log loss 0.240987.
- [x] Train CAT-F3C 20K: selected iteration 1,384; locked-test log loss
  0.240590, Brier 0.067652, ROC-AUC 0.742708, PR-AUC 0.172780, and safe
  selection 99.2995%.
- [x] Add an NN-only training mode so the 20K feature ablations reuse the same
  18-configuration search as F1 without redundantly fitting LR.
- [x] Launch a persistent unattended queue: wait for CAT-F3C, then run all 18
  NN-F2C trials followed by all 18 NN-F3C trials. Each trial is checkpointed;
  queue logs are `training/artifacts/nn_20k_queue.*.log`.
- [x] Complete the 18-trial NN-F2C 20K search: selected learning rate 0.001,
  dropout 0.1, and weight decay 0.0001; locked-test log loss 0.241972,
  Brier 0.067948, ROC-AUC 0.735311, PR-AUC 0.165222, and safe selection
  99.2942%. Total run time was 13.07 hours.
- [x] Complete the 18-trial NN-F3C 20K search: selected learning rate 0.0003,
  dropout 0.1, and weight decay 0.0001; locked-test log loss 0.242042,
  Brier 0.067933, ROC-AUC 0.735206, PR-AUC 0.166404, and safe selection
  99.2795%. Total run time was 15.00 hours.
- [x] Append 20K validation/test metrics and limitations to `model_metrics.md`.

## Modified Files

### Documentation and dependencies

- `Mortal/datasets/danger/implementation_progress.md`
- `Mortal/datasets/danger/feature_extraction_plan.md`
- `Mortal/datasets/danger/model_experiment_plan.md`
- `Mortal/datasets/danger/model_metrics.md`
- `Mortal/datasets/requirements.txt`
- `Mortal/mahjong-commentator/requirements.txt`

### Raw acquisition

- `Mortal/datasets/main.py`

### Shared evaluator

- `Mortal/mahjong-commentator/evaluator/defend.py`

### F1 training extraction

- `Mortal/mahjong-commentator/training/__init__.py`
- `Mortal/mahjong-commentator/training/extract_defense_features.py`
- `Mortal/mahjong-commentator/training/parquet_shower.py` — read-only,
  batch-based Parquet review utility with filters and summaries.
- `Mortal/mahjong-commentator/training/feature_extraction/__init__.py`
- `Mortal/mahjong-commentator/training/feature_extraction/state.py`
- `Mortal/mahjong-commentator/training/feature_extraction/split.py`
- `Mortal/mahjong-commentator/training/feature_extraction/features.py`
- `Mortal/mahjong-commentator/training/feature_extraction/schema.py`
- `Mortal/mahjong-commentator/training/feature_extraction/pipeline.py`
- `Mortal/mahjong-commentator/training/pipeline.md` — end-to-end call graph,
  data boundaries, files, functions, commands, and extension points.

### F1 model training

- `Mortal/mahjong-commentator/training/train_f1.py`
- `Mortal/mahjong-commentator/training/run_f1_1000.ps1`
- `Mortal/mahjong-commentator/training/modeling/data.py`
- `Mortal/mahjong-commentator/training/modeling/models.py`
- `Mortal/mahjong-commentator/training/modeling/evaluate.py`

### F2 behavioral extraction

- `training/feature_extraction/state.py` — public ordered discard snapshots.
- `training/feature_extraction/features.py` — cumulative `build_f2_row()`.
- `training/feature_extraction/schema.py` — versioned `F2_SCHEMA` and
  `F2C_SCHEMA`.
- `training/feature_extraction/pipeline.py` and
  `training/extract_defense_features.py` — `F2` extraction option.
- `tests/test_training_f1.py` — F2 allowlist, padding, and leakage checks.

### F3C strategic extraction

- `training/feature_extraction/state.py` — decision-time Riichi payment and
  kyotaku reconstruction.
- `training/feature_extraction/features.py` — cumulative `build_f3c_row()`.
- `training/feature_extraction/schema.py` — versioned `F3C_SCHEMA`.
- `training/feature_extraction/pipeline.py` and
  `training/extract_defense_features.py` — `F3C` extraction option.
- `tests/test_training_f1.py` — strategic schema, score rotation, tie, gap,
  dealer, and round-context checks.

### F2 model training

- `training/modeling/data.py` — cumulative F1/F2 encoders and preprocessing.
- `training/train_f1.py` — shared `--feature-set F1|F2` LR/MLP experiment.
- Selected F2 LR: `C=0.01`; calibrated test log loss `0.246843`, Brier
  `0.068847`, ROC-AUC `0.722455`, PR-AUC `0.159582`.
- Selected F2 MLP: learning rate `3e-4`, weight decay `1e-4`, dropout `0.1`;
  calibrated test log loss `0.247729`, Brier `0.069027`, ROC-AUC `0.720347`,
  PR-AUC `0.156551`.
- On this 1,000-game pilot, both F2 models underperformed their corresponding
  F1 models. This is evidence against the current wide slot encoding at this
  sample size, not a final claim about behavioral information.
- The two least-regularized LR trials reached the 200-iteration SAGA limit;
  interpret the pilot LR comparison with this convergence limitation recorded.

### LightGBM comparison

- `training/train_lightgbm.py` — resumable validation grid, early stopping,
  calibration, locked-test evaluation, subset metrics, and predictions.
- `requirements.txt` — pinned `lightgbm==4.6.0`.
- `training/artifacts/lgbm_f1_1000_seed17/`
- `training/artifacts/lgbm_f2c_1000_seed17/`
- `training/artifacts/lgbm_f3c_1000_seed17/`

### Additional tree-model comparison

- `training/train_tree_models.py` — shared resumable XGBoost, CatBoost, and
  bounded Random Forest validation grids and locked-test evaluation.
- `requirements-trees.txt` — pinned Python 3.12-compatible dependencies.
- `training/artifacts/{xgb,cat,rf}_{f1,f2c,f3c}_1000_seed17/`.

### Tests

- `Mortal/mahjong-commentator/tests/test_dataset_downloader.py`
- `Mortal/mahjong-commentator/tests/test_training_f1.py`
- `Mortal/mahjong-commentator/tests/test_parquet_shower.py`
- `Mortal/mahjong-commentator/tests/test_training_modeling.py`

### Generated sample artifacts

- `Mortal/datasets/raw/` — 10 complete Houou MJAI JSONL games plus metadata.
- `Mortal/datasets/processed/f1_sample_v1/` — split manifest, F1 Parquet
  partitions, summaries, duplicate report, and invalid-game report.

## Test Results

### Active 20,000-game scale run (started 2026-11-27)

- Downloaded 20,000 complete raw Houou games to `datasets/raw_20000/`.
- Streaming extraction is writing `datasets/processed/f1v2_20000/` with seed 17.
- Added disk-backed `.npy` encoded matrices and in-place standardization to
  avoid duplicating an estimated multi-gigabyte matrix on the 16 GB machine.
- Changed the large-run LR solver to float32-compatible SAGA; the solver is
  part of the immutable run identity.
- Added general `training/run_f1.ps1 -Games <N>` orchestration and
  `training/wait_and_train_f1.ps1` unattended extraction-to-training handoff.
- A 1,000-game disk-backed CUDA/SAGA smoke run completed successfully.
- The 20,000-game watcher writes `overnight.stdout.log` and
  `overnight.stderr.log` under
  `training/artifacts/f1v2_20000_seed17/`, then writes resumable per-trial
  checkpoints and final `results.json` in the same directory.
- Full suite after the scale changes: 147 tests passed in 12.126 seconds.

### 1,000-game F1v2 training pilot (2026-11-27)

- Dataset: 1,000 games; train/validation/test games = 700/150/150.
- Rows: train 610,669; validation 140,846; test 135,657.
- Test positives: 10,606 of 135,657 (7.82%).
- Encoding: 128 fixed features; training-only numeric standardization.
- Search: LR `C` in 0.01/0.1/1/10 and 18 equal-budget MLP configurations.
- Fit time recorded by checkpoints: 1,166.92 seconds (19.45 minutes), excluding
  extraction and final artifact refresh.
- Selected LR: `C=10`; calibrated test Brier 0.068596, log loss 0.244920,
  ROC-AUC 0.729481, PR-AUC 0.164842.
- Selected MLP: learning rate 0.0001, dropout 0.1, weight decay 0; calibrated
  test Brier 0.068912, log loss 0.246916, ROC-AUC 0.722425, PR-AUC 0.157413.
- Grouped safe selection over 14,129 target decisions: LR 99.2215% (110
  dangerous selections), MLP 99.2285% (109 dangerous selections).
- This single-seed pilot favors LR on probability/ranking metrics. The one-event
  safe-selection difference is not evidence of MLP superiority.
- Final suite: 147 tests passed in 11.795 seconds.

Artifacts are in
`Mortal/mahjong-commentator/training/artifacts/f1v2_1000_seed17/` and include
run identity, preprocessor, LR coefficients/model, MLP model, all trial
checkpoints, predictions, and `results.json`.

### F1v2 model-ready recomputation (2026-11-27)

- Added the strict `f1v2-2.1.0` schema and `--feature-set F1v2` extraction mode.
- Recomputed `Mortal/datasets/processed/f1v2_review/` from the current raw data.
- The partitions contain 29 columns: 24 approved logical inputs, four tracking
  columns (including hashed `decision_id`), and one target. `candidate`, `actual_discard`, and
  `candidate_was_actual` are absent.
- Output contains 11,650 rows: train 7,700, validation 1,197, test 2,753; no
  duplicates or invalid games.
- Full suite: 142 tests passed in 21.077 seconds.

### F1 review recomputation (2026-11-27)

- Recomputed from `Mortal/datasets/raw/` into
  `Mortal/datasets/processed/f1_review_v2/` with split seed 17.
- Input contained 12 files representing 10 unique games; duplicate and invalid
  game counts were both zero.
- Output contains 11,650 rows: train 7,700, validation 1,197, test 2,753.
- Positive `label_can_ron_candidate` counts are train 548, validation 51, and
  test 154.
- `parquet_shower.py --summary --limit 5` successfully read the train
  partition: 63 columns, 7 games, and 7,700 rows.

### Complete suite

Command:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'
```

Result: **141 tests passed** in 20.094 seconds.

The suite includes all existing commentator tests and the new F1 tests.

### Focused final regression

Result: **34 tests passed** in 0.559 seconds for downloader, shared defense, and
F1 extraction tests.

### Real 10-game extraction

- Seed: 17
- Unique games: 10
- Duplicates: 0
- Invalid games: 0
- Train games: 7
- Validation games: 1
- Test games: 2
- Train rows: 7,700 (548 positive)
- Validation rows: 1,197 (51 positive)
- Test rows: 2,753 (154 positive)

Manual inspection confirmed:

- A candidate `5m` row whose target wait was exactly `5m` labeled 1.
- A Genbutsu `1s` row labeled 0.
- F1 output has 63 typed columns.
- Visible-count and Suji-line vector lengths are 34 and 18.

## Known Bugs and Limitations

- F1 supports accepted-Riichi targets only.
- Accepted Riichi supplies yaku; non-Riichi yaku validation remains deferred.
- Temporary furiten for non-Riichi targets is not implemented. A passed legal
  Ron after accepted Riichi is tracked as persistent Riichi furiten.
- Remaining-wall size is excluded because kan/rinshan semantics are not yet
  verified.
- Full-information logs are required; games containing required hidden `?`
  tiles are reported invalid.
- F1 currently stores flat `label_*` columns instead of the originally proposed
  nested label struct. Prefix separation and model allowlisting still prevent
  leakage; nesting can be reconsidered before the schema is frozen.
- F2 raw sequence encodings and F3 score features are not present in F1 schema.
- One-file-per-game raw storage is simple and auditable but may need sharding
  before downloading millions of games.
- The 10-game sample is a pipeline validation set, not sufficient for research
  results or model training conclusions.
- Raw download and processed output directories intentionally reject reuse when
  they already contain game/extraction files, preventing accidental stale mixes.
- Existing unrelated working-tree changes were preserved.

## Deviations from Original Proposal

- Implementation was staged with F1 first by explicit user instruction.
- Labels are flat prefixed columns in schema version `f1-1.0.0`.
- Accepted-Riichi labels use exact structural completion plus permanent/Riichi
  furiten; the general scorer wrapper is deferred until non-Riichi targets.
- Decision-time scores, F3C extraction, encoding, and 1,000-game training are
  implemented.
- Raw storage currently uses one JSONL event file per game rather than large
  shards.

## Remaining Tasks

- Profile and decide raw sharding before large-scale download.
- Review additional 1,000-game situations and label distributions before a
  10,000- or 50,000-game scale-up.
- Add broader real-log fixtures for calls, kans, double Ron, and rare endings.
- Freeze `f1v2-2.1.0` after pilot review.
- Decide whether to run the optional F2 ablation fields separately.
- Decide whether F3C warrants a larger-corpus run; the 1,000-game pilot did not
  improve over F2C or F1.
- Add repeated seeds and game-level bootstrap before making final research
  claims.
- Implement the strict published-statistics baseline before formal comparison.

## Commands

Download a fresh 10-game raw directory:

```powershell
cd Mortal\datasets
..\mahjong-commentator\.venv\Scripts\python.exe main.py --output-dir raw_new --max-games 10
```

Extract F1:

```powershell
cd Mortal\mahjong-commentator
.venv\Scripts\python.exe training\extract_defense_features.py \
  --input ..\datasets\raw_new \
  --output ..\datasets\processed\f1_new \
  --seed 17
```

Extract strict model-ready F1v2:

```powershell
cd Mortal\mahjong-commentator
.venv\Scripts\python.exe training\extract_defense_features.py `
  --input ..\datasets\raw `
  --output ..\datasets\processed\f1v2_review `
  --seed 17 `
  --feature-set F1v2
```

Use new directories because existing extraction directories are protected
against accidental overwrite.

## Recommended Next Steps

Review the F1 schema and sample statistics, then either:

1. approve a larger raw download/F1 extraction after selecting a sharding
   strategy; or
2. approve F2 behavioral extraction while preserving the same game manifest and
   row identities.

## 2026-11-29: Exact CLI Baseline Evaluation

Completed tasks:

- Added `training/evaluate_houou_baseline.py`.
- Replayed all 3,000 locked test games and scored the exact
  `houou_cheat_sheet_heuristic_v1` CLI output.
- Verified exact ordered alignment of all 2,742,497 row IDs with CAT-F3C.
- Computed standard metrics, Genbutsu subsets, safe selection, and 2,000-sample
  paired whole-game bootstrap intervals.
- Recorded the executive comparison in `model_metrics.md`.

Modified files:

- `mahjong-commentator/training/evaluate_houou_baseline.py`
- `datasets/danger/model_metrics.md`
- `datasets/danger/implementation_progress.md`

Test and evaluation results:

- Script compilation passed under the project `.venv`.
- Full replay completed without invalid games or row mismatches.
- CLI baseline: log loss 0.291440, Brier 0.072097, ROC-AUC 0.631378,
  PR-AUC 0.104421, ECE-10 0.035182, safe selection 0.989448.
- CAT-F3C: log loss 0.240590, Brier 0.067652, ROC-AUC 0.742708,
  PR-AUC 0.172780, ECE-10 0.000921, safe selection 0.992995.
- CAT relative error reduction: 17.45% log loss and 6.17% Brier.
- Paired whole-game 95% CI for baseline-minus-CAT: log loss
  [0.04965, 0.05202], Brier [0.004297, 0.004585].

Artifact:

- `mahjong-commentator/training/artifacts/houou_baseline_20000_seed17/`
  contains `results.json` and aligned `test_predictions.npz`.

Known limitations:

- This remains one deterministic split seed, although the paired game-level
  intervals show the baseline-to-CAT difference is not sampling noise within
  this test corpus.
- The baseline is the exact deployed extended heuristic, not a strict literal
  reproduction of only the published cheat-sheet table.
- Baseline output is uncalibrated by design; CAT temperature is selected using
  validation only. Ranking metrics independently confirm the improvement.

Recommended next steps:

- Use a second game split seed only as a robustness replication, not for
  choosing new CAT hyperparameters.
- If deployment is planned, benchmark CAT inference inside the CLI and define
  a fallback for missing model artifacts.
