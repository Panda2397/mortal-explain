# Tenpai Model Results

Category: **Tenpai**  
Last updated: 2026-12-01  
Datasets: T1/T2/T3 1K and T1/T2 20K Houou games, split seed 17

## Executive conclusion

T1 successfully predicts structural tenpai for non-Riichi opponents. Both
learned models outperform the two historical baselines on the identical locked
150-game test split. LightGBM-T1 is strongest on every reported metric.

| Predictor | Log loss ↓ | Brier ↓ | ROC-AUC ↑ | PR-AUC ↑ | ECE-10 ↓ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical constant (8.7970%) | 0.300970 | 0.081343 | 0.500000 | 0.089319 | **0.001349** |
| Houou turn/call statistics | 0.200751 | 0.059164 | 0.902592 | 0.503266 | 0.029746 |
| Logistic regression T1 | 0.182828 | 0.054183 | 0.916708 | 0.564312 | 0.008782 |
| Neural network T1 | 0.177688 | 0.052729 | 0.921720 | 0.583472 | 0.005414 |
| LightGBM T1 | **0.175120** | **0.051845** | **0.923771** | **0.594439** | 0.003442 |

Relative to the Houou heuristic, LightGBM reduces log loss by 12.77% and
Brier error by 12.37%, while increasing ROC-AUC by 0.02118 and PR-AUC by
0.09117. The historical constant has low ECE only because the train and test
prevalence are close; it has no discrimination (`ROC-AUC = 0.5`).

These are single-split 1K pilot results. They support proceeding to audit and
larger-corpus replication, but they are not a final deployment claim.

## Dataset and target

| Split | Games | Rows | Positives | Prevalence |
| --- | ---: | ---: | ---: | ---: |
| Train | 700 | 990,066 | 87,096 | 8.7970% |
| Validation | 150 | 221,080 | 19,848 | 8.9777% |
| Locked test | 150 | 215,017 | 19,205 | 8.9319% |

One row represents one non-Riichi target opponent immediately before another
player's discard. The label is 1 when the target hidden hand has structural
shanten zero. Riichi targets are excluded and receive a deterministic 1.0
override at inference.

## Baseline definitions

### Historical empirical constant

The constant is calculated from training history only:

```text
87,096 positive training states / 990,066 training states = 8.7970%
```

Every validation/test row receives 8.7970%. This is an aggregate historical
state-frequency baseline, not a published table and not a learned classifier.

### Houou statistics

The existing `_interpolated_open_tenpai(turn, open_meld_count)` heuristic uses
turn and public call count. It varies by situation but is not calibrated to
this training corpus. It strongly ranks tenpai states but overpredicts several
probability buckets, reflected in ECE 0.029746.

## Selected configurations

| Model | Selection |
| --- | --- |
| Logistic regression | Validation selected `C=10`; `C=0.1,1,10` were nearly identical; validation-only temperature 1.0082 |
| LightGBM | 15 leaves, minimum child 200, learning rate 0.03; validation early stopping selected iteration 875; temperature 0.9924 |
| Neural network | 18 validation trials; selected trial 12: learning rate `3e-4`, weight decay `1e-4`, dropout `0.1`; temperature 1.0402 |

T1 has 167 encoded observable inputs. Hidden hands, shanten, labels, future
actions, candidate tiles, and IDs are excluded through a fixed allowlist.

CatBoost was not run because it is unavailable in the active Python 3.14
environment. LightGBM was used as the boosted-tree pilot comparison. This
deviation is recorded rather than silently changing the result label.

## Artifacts

Directory: `mahjong-commentator/training/artifacts/tenpai_t1_1000_seed17/`

| File | Contents |
| --- | --- |
| `results.json` | Complete configuration, validation trials, baselines, and test metrics |
| `logistic_regression.joblib` | Selected LR model |
| `lightgbm.joblib` | Selected boosted-tree model |
| `mlp.pt` | Validation-selected neural network |
| `preprocessing.npz` | Training-only mean/std and feature names |
| `test_predictions.npz` | Aligned labels and probabilities for all four predictors |

## Limitations and next decisions

- Results use one 1K corpus and one split seed.
- Game-level confidence intervals are still pending.
- Open-hand and Damaten rows require manual real-game label inspection.
- The test set must not be reused to tune T1 features or configurations.
- T2/T3 and 20K configurations must be selected from training/validation and
  predeclared before another locked-test evaluation.

## T2/T3 1,000-game ablation

T2 adds fixed-width ordered target discards to T1. T3 adds decision-time
public scores, placement/gap indicators, dealer state, kyoku, honba, and
kyotaku. All feature sets use the same seed-17 games, rows, and labels.

| Feature/model | Log loss | Brier | ROC-AUC | PR-AUC | ECE-10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| T2 logistic regression | 0.190319 | 0.055111 | 0.913915 | 0.559834 | 0.014641 |
| T2 neural network | 0.182244 | 0.054328 | 0.917919 | 0.557329 | 0.006147 |
| T2 LightGBM | 0.175807 | 0.052024 | 0.922974 | 0.592364 | **0.003493** |
| T3 logistic regression | 0.189608 | 0.055007 | 0.915188 | 0.561511 | 0.015305 |
| T3 neural network | 0.180917 | 0.053992 | 0.919041 | 0.559667 | 0.004534 |
| T3 LightGBM | **0.174782** | **0.051827** | **0.924413** | **0.592979** | 0.003554 |

T3 improves log loss slightly over T2 for LR, NN, and LightGBM. The largest
absolute reduction is only 0.001327 (NN), so the strategic context is useful
but incremental on this 1K pilot. T3-LightGBM is the strongest T2/T3 pilot
model. T3 was not scaled to 20K because the available time was prioritized for
the controlled T1/T2 scale comparison.

## 20,000-game scale conclusion

Both T1 and T2 use the identical seed-17 split and identical decision-target
rows: 20,386,239 train, 4,367,967 validation, and 4,350,552 locked test. The
20K neural configuration was inherited from the corresponding 1K validation
study rather than retuned on the 20K test set.

| Feature/model | Log loss | Brier | ROC-AUC | PR-AUC | ECE-10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| T1 streamed linear logit | 0.181478 | 0.053712 | 0.917348 | 0.577637 | 0.006677 |
| T1 neural network | **0.171339** | **0.050693** | **0.926925** | **0.619208** | **0.002435** |
| T2 streamed linear logit | 0.180133 | 0.053286 | 0.919507 | 0.584150 | 0.006927 |
| T2 neural network | 0.171956 | 0.050853 | 0.926605 | 0.616928 | 0.003853 |

The extra ordered-discard inputs help the linear model slightly but do not
improve the neural model. NN-T1 20K is the recommended model: it has lower log
loss and Brier error, higher ROC/PR-AUC, better calibration, fewer inputs, and
lower inference cost than NN-T2 20K. These 20K runs streamed every row from all
games; they did not subsample decision states.
