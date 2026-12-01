# Tenpai Model Implementation Progress

Last updated: 2026-11-29  
Status: T1/T2/T3 1K and T1/T2 20K experiments complete

User-approved continuation: finish the active NN-T1 search, then implement,
extract, and train the 1,000-game T2 ordered-behavior ablation. T2 work is
queued and must not interrupt the active NN process.

## Approved scope

- Structural tenpai (`shanten == 0`) label.
- One row per pre-discard decision and non-Riichi target opponent.
- Deterministic 1.0 inference override for legal Riichi.
- T1 first on the existing seed-17 1,000-game corpus.
- Hidden labels separated from observable features.

## Completed

- [x] Created the tenpai pre-implementation plan.
- [x] Added typed T1 schema and separate feature/label modules.
- [x] Added streaming extraction using existing replay, shanten, manifest, and
  partition writer implementations.
- [x] Completed T1 extraction from 1,000 games with zero invalid or duplicate
  games.
- [x] Audited fixed vector widths, meld/turn ranges, labels, and split counts.
- [x] Trained and evaluated historical constant, Houou heuristic, logistic
  regression, and LightGBM on identical rows.
- [x] Created `tenpai/model_metrics.md` and persisted all model artifacts and
  aligned test predictions.
- [x] Completed the predeclared 18-trial T1 neural-network validation search;
  trial 12 selected by validation and evaluated once on locked test.
- [x] Audited maximum target discard sequence width for T2 (21 slots).
- [x] Implemented aligned T2 schema and extraction.
- [x] Trained T2 historical baselines, LR, boosted tree, and the same NN search.
- [x] Extracted aligned T2 from 1,000 games: 990,066/221,080/215,017
  rows, zero invalid games, and exact T1 row-ID/label equality.
- [x] Trained T2 LR, LightGBM, and all 18 NN trials. Locked-test log loss:
  LR 0.190319; LightGBM 0.175807; NN 0.182244. NN validation selected trial
  11 (`lr=3e-4`, `weight_decay=1e-4`, `dropout=0`).
- [x] Implemented T3 as T2 plus decision-time public strategic context; schema,
  compilation, and feature widths (T1=167, T2=923, T3=944) validated.
- [x] Added resumable `training/run_tenpai_overnight.ps1` to wait for T2,
  extract/train T3 on 1K, then extract and train T1/T2 on 20K.
- [x] Added `training/train_tenpai_scale.py`, which streams every 20K row from
  Parquet rather than materializing an unsafe 100+ GB T2 dense matrix.

## Modified files

- `training/tenpai_extraction/__init__.py`
- `training/tenpai_extraction/features.py`
- `training/tenpai_extraction/labels.py`
- `training/tenpai_extraction/schema.py`
- `training/tenpai_extraction/pipeline.py`
- `training/extract_tenpai_features.py`
- `datasets/tenpai/implementation_progress.md`
- `tests/test_tenpai_extraction.py`
- `training/train_tenpai.py`
- `training/train_tenpai_nn.py`
- `datasets/tenpai/model_metrics.md`

## T1 1,000-game extraction result

| Split | Games | Rows | Tenpai labels | Prevalence |
| --- | ---: | ---: | ---: | ---: |
| Train | 700 | 990,066 | 87,096 | 8.7970% |
| Validation | 150 | 221,080 | 19,848 | 8.9777% |
| Test | 150 | 215,017 | 19,205 | 8.9319% |
| Total | 1,000 | 1,426,163 | 126,149 | 8.8454% |

Artifact: `datasets/processed/tenpai_t1_1000/`

Baseline definitions:

- **Empirical historical constant:** training tenpai prevalence, 87,096 /
  990,066 = 8.7970%, applied unchanged to every row. This measures whether a
  model improves over the aggregate historical state frequency.
- **Houou statistics heuristic:** turn- and open-call-dependent probabilities
  from `_interpolated_open_tenpai()`. This measures whether learned features
  improve over published aggregate situational statistics.

Audit results:

- Zero invalid and zero duplicate games.
- Exact 700/150/150 complete-game split using seed 17.
- Every 34-type vector has width 34.
- Observed target open-meld count range: 0–4.
- Observed actor turn range: 1–21.
- Riichi targets are excluded from rows by construction.
- Labels are generated separately with existing structural shanten logic.

Observed subgroup prevalence across all splits:

| Subgroup | Rows | Tenpai rate |
| --- | ---: | ---: |
| Turns 1–6 | 740,662 | 1.3970% |
| Turns 7–11 | 450,104 | 12.2849% |
| Turns 12+ | 235,397 | 25.7042% |
| 0 open melds | 1,139,963 | 2.7013% |
| 1 open meld | 198,411 | 23.8586% |
| 2 open melds | 74,860 | 49.6634% |
| 3 open melds | 12,741 | 83.5963% |
| 4 open melds | 188 | 100.0000% |

These trends are plausible and confirm why turn and call count are necessary
baseline features. They are not model results and do not replace hand-audited
open-hand fixtures.

## Test results

- `test_tenpai_extraction.py`: 2/2 passed.
- Existing focused training suite: 19/19 passed.
- Python compilation passed for all new extraction modules.
- Markdown/code diff whitespace check passed.

## T1 1,000-game model result

| Predictor | Test log loss | Brier | ROC-AUC | PR-AUC | ECE-10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical constant | 0.300970 | 0.081343 | 0.500000 | 0.089319 | 0.001349 |
| Houou heuristic | 0.200751 | 0.059164 | 0.902592 | 0.503266 | 0.029746 |
| LR-T1 | 0.182828 | 0.054183 | 0.916708 | 0.564312 | 0.008782 |
| LGBM-T1 | **0.175120** | **0.051845** | **0.923771** | **0.594439** | 0.003442 |
| NN-T1 | 0.177688 | 0.052729 | 0.921720 | 0.583472 | 0.005414 |

Training completed in 127.8 seconds. LR validation selected `C=10` from
`0.1, 1, 10`; all were effectively tied. LightGBM validation early stopping
selected iteration 875.

Deviation: CatBoost could not run in the active Python 3.14 environment because
the package is unavailable. LightGBM provided the boosted-tree pilot instead.
No package installation or environment mutation was performed.

Artifacts: `mahjong-commentator/training/artifacts/tenpai_t1_1000_seed17/`.

NN-T1 used the same 18-configuration validation search as the danger neural
models. Trial 12 was selected: learning rate `3e-4`, weight decay `1e-4`,
dropout `0.1`, batch size 8192. It beats LR-T1 but trails LGBM-T1.

## Remaining

- Hand-audit representative open-tenpai and Damaten rows before 20K scaling.
- Add paired whole-game confidence intervals.
- Decide whether to repair the Python 3.12 CatBoost environment for a direct
  CAT-T1 comparison.
- Predeclare any 20K configuration using validation evidence only.

## Completed 20K scale results (2026-12-01)

- [x] Extracted aligned T1 and T2 from 20,000 games with zero invalid games:
  20,386,239 train, 4,367,967 validation, and 4,350,552 locked-test rows.
- [x] Trained streamed T1 linear-logit and pilot-selected NN on every row.
- [x] Trained streamed T2 linear-logit and pilot-selected NN on every row.
- [x] Stopped the watchdog after all queued results were committed.

| Feature/model | Test log loss | Brier | ROC-AUC | PR-AUC | ECE-10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| T1 20K linear logit | 0.181478 | 0.053712 | 0.917348 | 0.577637 | 0.006677 |
| T1 20K NN | **0.171339** | **0.050693** | **0.926925** | **0.619208** | **0.002435** |
| T2 20K linear logit | 0.180133 | 0.053286 | 0.919507 | 0.584150 | 0.006927 |
| T2 20K NN | 0.171956 | 0.050853 | 0.926605 | 0.616928 | 0.003853 |

T2 20K NN completed immediately before the user requested that it be skipped;
no additional run was started. T1 NN is slightly stronger than T2 NN on every
reported locked-test metric, so ordered discard history did not improve this
20K experiment. The recommended tenpai model from this study is NN-T1 20K.

## Overnight 2026-11-29 run

The unattended controller is `training/run_tenpai_overnight.ps1`; persistent
output is written to `training/tenpai_overnight.log`. Every stage checks for a
completed artifact before running, while NN searches retain per-trial
checkpoints. The sequence is T2-1K NN completion, T3-1K extraction and model
comparison, T1-20K extraction/training, then T2-20K extraction/training.

The 20K neural configuration is copied from the corresponding 1K
validation-selected result; the 20K locked test does not choose
hyperparameters. Training and preprocessing stream all decision-target rows
from all games. The scale trainer evaluates a streamed linear-logit model and
the pilot-selected MLP. A 20K LightGBM run is intentionally not queued because
the current dense one-hot implementation would exceed the measured 86.5 GB
free-space/RAM safety budget; this limitation is explicit in `results.json`.

T3 extraction subsequently completed with zero invalid games and exact T1/T2
row and label counts. Its first classical-model attempt crossed peak memory
after LightGBM fitting, before artifacts were committed. The trainer now
releases the standardized full matrix after LR; the resumable watcher restarted
T3 training without re-extracting data.

Update 2026-11-30: the T3 run repeated the same hard failure after LightGBM
iteration 437 despite releasing both standardized and raw training matrices.
LR validation log loss was 0.186648 and LightGBM validation log loss was
0.173144, but no locked-test artifact was committed. After multiple identical
watchdog retries, automatic restart was paused to prevent wasted compute. T3
now requires batch-streamed evaluation/training before the 20K queue resumes.

Resolution: staged LR/LightGBM loading and batch-streamed NN encoding removed
the memory peak. T3 completed all 18 NN trials and locked-test evaluation:
LR 0.189608, LightGBM 0.174782, and NN 0.180917 log loss. The later T1/T2 20K
runs also completed; the watchdog was stopped after artifacts were committed.
