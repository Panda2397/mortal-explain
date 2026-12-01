# Mahjong Defense Model Results

Category: **Danger**

Last updated: 2026-11-29  
Dataset: 1,000- and 20,000-game Houou experiments, split seed 17  
Status: model comparisons and the exact CLI Houou-baseline comparison are complete

This file is the persistent results ledger for comparing model families,
feature sets, and hyperparameters. Validation metrics select hyperparameters.
The locked test metrics are reported only for the selected configuration and
must not be used to select a trial.

Related source-of-truth documents:

- `model_experiment_plan.md` — experiment design and proposed F2C.
- `implementation_progress.md` — implementation and test status.
- `metrics.md` — metric definitions and evaluation policy.
- `mahjong-commentator/training/artifacts/*/results.json` — machine-readable
  complete results.

## Executive Conclusion

The experiment predicts whether an accepted-Riichi opponent can legally Ron a
candidate tile at the current discard decision. Every feature set uses the
same 1,000 games, 887,172 candidate-target rows, labels, and 70/15/15 game
split. Thus metric differences measure model architecture or added inputs—not
different examples.

Current evidence is:

- F1 logistic regression remains the strongest simple linear baseline.
- F2W's 20 ordered discard slots increase width from 128 to 870 and perform
  worse at this sample size.
- F2C reduces behavioral width to 241. It improves the MLP over MLP-F1, but
  LR-F2C still does not beat LR-F1.
- F3C adds 30 public strategic inputs to F2C (271 total). On this pilot it does
  not improve F2C: LR-F3C is slightly worse on log loss and ROC-AUC, while
  MLP-F3C is worse on every primary probability/discrimination metric.
- Boosting changes the conclusion: LGBM-F3C is best for log loss and ROC-AUC,
  while CAT-F3C is best for Brier and PR-AUC. Strategic inputs appear useful
  when boosted trees can learn nonlinear interactions. LGBM-F2C has the best
  safe-selection rate, so no single model wins every objective.
- XGBoost is competitive but does not win a primary metric. Random Forest is
  worse than boosting and LR, and becomes slower and less accurate with the
  larger F2C/F3C inputs.
- On the identical 20K locked test split, CAT-F3C substantially outperforms the
  exact CLI Houou heuristic. The paired whole-game intervals exclude zero for
  both log loss and Brier score, so this difference is not plausible row noise.

### Exact cumulative input blocks

| Block | Parquet source features | Numerical model encoding |
| --- | --- | ---: |
| F1 candidate identity | Rank, suit, terminal, honor, target-relative Yakuhai | 17 |
| F1 situation and defensive evidence | Turn, round wind, Riichi count, visible[34], Dora[34], Dora proximity, target dealer, Genbutsu, Suji category/direction/18 lines, live Suji, Kabe and One Chance | 111 |
| F2C behavior | Target tedashi[34], tsumogiri[34], declaration tile, total/pre-/post-Riichi discard counts, last-six suit/terminal/tsumogiri/repetition summaries, tsumogiri run | 113 |
| F3C scores | Four actor-relative scores and target-minus-actor score | 5 |
| F3C placement | Actor/target placement one-hots and two tie flags | 10 |
| F3C score boundaries | Nearest above/below gaps for actor and target plus four missing flags | 8 |
| F3C round strategy | Actor dealer, kyoku one-hot, honba, kyotaku | 7 |

Widths are cumulative: F1 = 128, F2C = 241, and F3C = 271. Target dealer and
round wind already belong to F1, so F3C does not duplicate them. Hidden hands,
waits, future actions, the actual discard, and round outcomes are never model
inputs. All-last is excluded because game-length rules are not reliably encoded.

## 1. Feature Sets

| Feature set | State | Width | Definition |
| --- | --- | ---: | --- |
| F1 | Trained | 128 | Candidate rank/suit/type, Yakuhai, turn and round wind, Riichi pressure, visible counts[34], Dora counts[34], candidate visibility/Dora/proximity, target dealer, Genbutsu, Suji category/direction/lines, live Suji count, Kabe, and One Chance |
| F2W | Trained | 870 | F1 plus 20 ordered target-discard slots. Each slot has presence, 34-type tile one-hot, tsumogiri, and Riichi-declaration marker; also target discard count and discards since Riichi |
| F2C | Trained | 241 | F1 plus compact tedashi/tsumogiri tile histograms, declaration tile, discard timing counts, and last-six summaries |
| F3C | Trained | 271 | F2C plus decision-time scores, placements/ties/gaps, actor dealer, kyoku, honba, and kyotaku |

F3C is the controlled strategic extension of F2C. Its 271-input model view is
241 F2C inputs plus 30 strategic inputs.
Target dealer and round wind are not added again because F1 already contains
them. All-last is excluded because the logs do not yet provide a reliable
ruleset/game-length interpretation.

In this ledger, “F2” means the completed wide chronological representation
F2W unless explicitly written as F2C.

### Why tile strings are one-hot encoded

Parquet may store a human-readable tile such as `5m`, but logistic regression
and the MLP require numerical tensors and cannot consume strings directly. A
single integer tile ID would introduce a false continuous ordering: it would
suggest that tile 20 is “greater than” tile 3 and that numerical distance
between IDs has consistent strategic meaning across suit boundaries.

One-hot encoding gives every normalized tile type an independent input:

```text
tile = 5m  ->  [1m=0, 2m=0, ..., 5m=1, ..., C=0]
```

This is appropriate for categorical identity and is usable by both LR and MLP,
which keeps their input representation controlled. In F2W, 20 positions × 34
tile categories account for 680 inputs; presence, tsumogiri, declaration flags,
and two counts bring the behavioral delta to 742 inputs.

Raw strings, integer IDs, one-hot vectors, and embeddings serve different
purposes:

| Representation | LR usable | Categorical meaning preserved | Main tradeoff |
| --- | --- | --- | --- |
| Raw string | No | Yes | Cannot enter current models |
| Integer ID | Technically | No | Imposes false numeric order |
| One-hot | Yes | Yes | Wide and sparse |
| Learned embedding | Not directly | Yes | Requires a different neural architecture |

F2C remains LR/MLP-compatible but replaces position-wise tile one-hots with
two 34-value count histograms. It loses exact chronological positions while
retaining which tile types were discarded by tedashi versus tsumogiri.

## 2. Controlled Training Setup

| Setting | Value |
| --- | --- |
| Games | 700 train / 150 validation / 150 test |
| Rows | 610,669 train / 140,846 validation / 135,657 test |
| Label | Accepted-Riichi target can legally Ron the candidate |
| LR grid | `C ∈ {0.01, 0.1, 1, 10}` |
| MLP architecture | `input → 64 → 32 → 1` |
| MLP learning rates | `1e-4, 3e-4, 1e-3` |
| MLP weight decay | `0, 1e-5, 1e-4` |
| MLP dropout | `0, 0.1` |
| Maximum epochs | 50 |
| Early stopping | Validation log loss, patience 5 |
| Training seed | 17 |
| Selection metric | Lowest validation log loss |
| Calibration | Temperature fitted on validation logits |

Different feature sets may select different hyperparameters from the identical
grid. That is the primary tuned comparison. The model architecture, candidate
rows, labels, split, seed, and search grid remain controlled.

The MLP is therefore trained **18 times per feature set**:

```text
3 learning rates × 3 weight-decay values × 2 dropout values = 18 trials
```

These are hyperparameter-search trials, not an ensemble. Validation log loss
selects one trial, and only the selected configuration supplies the reported
locked-test metrics. F1 and F2W each have their own 18-trial search.

## 3. Logistic Regression Validation Trials

Lower log loss and Brier are better; higher ROC-AUC and PR-AUC are better.
“Selected” is based only on validation log loss.

| Features | C | Iterations | Converged | Validation log loss | Brier | ROC-AUC | PR-AUC | Seconds | Selected |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| F1 | 0.01 | 39 | Yes | 0.240601 | 0.066898 | 0.732440 | 0.166756 | 3.1 | No |
| F1 | 0.1 | 32 | Yes | 0.240106 | 0.066884 | 0.732449 | 0.167363 | 2.6 | No |
| F1 | 1 | 45 | Yes | 0.240006 | 0.066880 | 0.732695 | 0.167383 | 3.6 | No |
| F1 | 10 | 44 | Yes | **0.239980** | **0.066876** | **0.732811** | **0.167458** | 3.4 | **Yes** |
| F2W | 0.01 | 200 | No — limit | **0.241796** | **0.067159** | **0.726660** | **0.159129** | 596.3 | **Yes** |
| F2W | 0.1 | 200 | No — limit | 0.241807 | 0.067265 | 0.724433 | 0.157359 | 559.5 | No |
| F2W | 1 | 50 | Yes | 0.241846 | 0.067277 | 0.724212 | 0.157094 | 140.3 | No |
| F2W | 10 | 50 | Yes | 0.241846 | 0.067277 | 0.724209 | 0.157093 | 138.0 | No |
| F2C | 0.01 | 200 | No — limit | 0.241125 | 0.067032 | **0.730009** | 0.160866 | 419.0 | No |
| F2C | 0.1 | 174 | Yes | 0.240654 | **0.067029** | 0.729979 | **0.160992** | 332.3 | No |
| F2C | 1 | 12 | Yes | 0.240639 | 0.067030 | 0.729960 | 0.160988 | 23.2 | No |
| F2C | 10 | 12 | Yes | **0.240639** | 0.067030 | 0.729961 | 0.160988 | 23.6 | **Yes** |

The selected F2W LR trial reached the 200-iteration SAGA limit. Its result is
retained as the completed pilot but carries a non-convergence limitation.

## 4. F1 MLP Validation Trials

| Trial | Learning rate | Weight decay | Dropout | Epochs run | Best validation log loss | Seconds | Selected |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0.0001 | 0 | 0.0 | 22 | 0.242652 | 96.1 | No |
| 2 | 0.0001 | 0 | 0.1 | 25 | **0.242437** | 108.7 | **Yes** |
| 3 | 0.0001 | 0.00001 | 0.0 | 22 | 0.242652 | 96.4 | No |
| 4 | 0.0001 | 0.00001 | 0.1 | 25 | **0.242437** | 110.5 | Tied, later trial |
| 5 | 0.0001 | 0.0001 | 0.0 | 22 | 0.242652 | 95.0 | No |
| 6 | 0.0001 | 0.0001 | 0.1 | 25 | **0.242437** | 109.2 | Tied, later trial |
| 7 | 0.0003 | 0 | 0.0 | 12 | 0.242654 | 52.0 | No |
| 8 | 0.0003 | 0 | 0.1 | 13 | 0.242584 | 57.2 | No |
| 9 | 0.0003 | 0.00001 | 0.0 | 12 | 0.242654 | 51.9 | No |
| 10 | 0.0003 | 0.00001 | 0.1 | 13 | 0.242584 | 57.5 | No |
| 11 | 0.0003 | 0.0001 | 0.0 | 12 | 0.242651 | 52.0 | No |
| 12 | 0.0003 | 0.0001 | 0.1 | 13 | 0.242628 | 57.3 | No |
| 13 | 0.001 | 0 | 0.0 | 8 | 0.243135 | 35.1 | No |
| 14 | 0.001 | 0 | 0.1 | 8 | 0.243026 | 34.8 | No |
| 15 | 0.001 | 0.00001 | 0.0 | 8 | 0.243135 | 35.0 | No |
| 16 | 0.001 | 0.00001 | 0.1 | 8 | 0.243026 | 35.7 | No |
| 17 | 0.001 | 0.0001 | 0.0 | 8 | 0.243075 | 34.8 | No |
| 18 | 0.001 | 0.0001 | 0.1 | 8 | 0.242993 | 35.1 | No |

Trials 2, 4, and 6 have the same recorded validation loss at stored precision.
The deterministic selection rule retains the first minimum, trial 2.

## 5. F2W MLP Validation Trials

| Trial | Learning rate | Weight decay | Dropout | Epochs run | Best validation log loss | Seconds | Selected |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0.0001 | 0 | 0.0 | 22 | 0.242929 | 113.4 | No |
| 2 | 0.0001 | 0 | 0.1 | 22 | 0.242669 | 109.1 | No |
| 3 | 0.0001 | 0.00001 | 0.0 | 22 | 0.242929 | 94.5 | No |
| 4 | 0.0001 | 0.00001 | 0.1 | 22 | 0.242669 | 94.5 | No |
| 5 | 0.0001 | 0.0001 | 0.0 | 22 | 0.242929 | 94.0 | No |
| 6 | 0.0001 | 0.0001 | 0.1 | 22 | 0.242669 | 95.1 | No |
| 7 | 0.0003 | 0 | 0.0 | 11 | 0.242505 | 47.4 | No |
| 8 | 0.0003 | 0 | 0.1 | 12 | 0.242518 | 52.1 | No |
| 9 | 0.0003 | 0.00001 | 0.0 | 11 | 0.242505 | 47.6 | No |
| 10 | 0.0003 | 0.00001 | 0.1 | 12 | 0.242518 | 52.2 | No |
| 11 | 0.0003 | 0.0001 | 0.0 | 11 | 0.242468 | 47.4 | No |
| 12 | 0.0003 | 0.0001 | 0.1 | 12 | **0.242461** | 52.4 | **Yes** |
| 13 | 0.001 | 0 | 0.0 | 8 | 0.244568 | 34.6 | No |
| 14 | 0.001 | 0 | 0.1 | 10 | 0.243775 | 43.8 | No |
| 15 | 0.001 | 0.00001 | 0.0 | 8 | 0.244568 | 34.7 | No |
| 16 | 0.001 | 0.00001 | 0.1 | 10 | 0.243775 | 43.5 | No |
| 17 | 0.001 | 0.0001 | 0.0 | 10 | 0.244168 | 43.0 | No |
| 18 | 0.001 | 0.0001 | 0.1 | 10 | 0.243822 | 43.6 | No |

## 6. F2C MLP Validation Trials

| Trial | Learning rate | Weight decay | Dropout | Epochs run | Best validation log loss | Seconds | Selected |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0.0001 | 0 | 0.0 | 24 | 0.243223 | 191.7 | No |
| 2 | 0.0001 | 0 | 0.1 | 25 | **0.243163** | 199.9 | **Yes** |
| 3 | 0.0001 | 0.00001 | 0.0 | 24 | 0.243223 | 190.7 | No |
| 4 | 0.0001 | 0.00001 | 0.1 | 25 | **0.243163** | 198.7 | Tied, later trial |
| 5 | 0.0001 | 0.0001 | 0.0 | 24 | 0.243223 | 189.0 | No |
| 6 | 0.0001 | 0.0001 | 0.1 | 25 | **0.243163** | 200.1 | Tied, later trial |
| 7 | 0.0003 | 0 | 0.0 | 13 | 0.243899 | 102.6 | No |
| 8 | 0.0003 | 0 | 0.1 | 13 | 0.243823 | 103.4 | No |
| 9 | 0.0003 | 0.00001 | 0.0 | 13 | 0.243899 | 102.4 | No |
| 10 | 0.0003 | 0.00001 | 0.1 | 13 | 0.243823 | 103.0 | No |
| 11 | 0.0003 | 0.0001 | 0.0 | 13 | 0.243889 | 63.8 | No |
| 12 | 0.0003 | 0.0001 | 0.1 | 13 | 0.243810 | 93.6 | No |
| 13 | 0.001 | 0 | 0.0 | 8 | 0.246024 | 63.8 | No |
| 14 | 0.001 | 0 | 0.1 | 9 | 0.245911 | 72.0 | No |
| 15 | 0.001 | 0.00001 | 0.0 | 8 | 0.246024 | 64.1 | No |
| 16 | 0.001 | 0.00001 | 0.1 | 9 | 0.245911 | 66.5 | No |
| 17 | 0.001 | 0.0001 | 0.0 | 8 | 0.245983 | 64.3 | No |
| 18 | 0.001 | 0.0001 | 0.1 | 8 | 0.245891 | 63.8 | No |

Trials 2, 4, and 6 tie at stored precision; the deterministic first-minimum
rule selects trial 2.

## 7. F3C Validation Trials

| C | Iterations | Log loss | Brier | ROC-AUC | PR-AUC | Selected |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0.01 | 134 | 0.241297 | 0.067067 | **0.729347** | 0.159657 | No |
| 0.1 | 200 | 0.240817 | **0.067067** | 0.729280 | **0.159716** | No — iteration limit |
| 1 | 15 | 0.240801 | 0.067067 | 0.729278 | 0.159714 | No |
| 10 | 15 | **0.240800** | 0.067067 | 0.729279 | **0.159716** | Yes |

The F3C MLP used the same 18-setting grid as every other feature set. The best
configuration was `lr=1e-4, weight_decay=0, dropout=0.1`, with validation log
loss 0.242750 at epoch 21. The same stored loss was reproduced for weight decay
`1e-5` and `1e-4`; deterministic first-minimum selection chooses zero. The
`3e-4` trials ranged from 0.243741 to 0.244179, and the `1e-3` trials from
0.245565 to 0.246029.

## 8. Selected Models — Locked Test Metrics

| Experiment | Selected hyperparameters | Log loss ↓ | Brier ↓ | ROC-AUC ↑ | PR-AUC ↑ | ECE-10 ↓ | Safe selection ↑ | µs/candidate ↓ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LR-F1 | `C=10` | 0.244920 | 0.068596 | 0.729481 | 0.164842 | **0.001861** | 0.992215 | 0.297 |
| MLP-F1 | `lr=1e-4, wd=0, dropout=0.1` | 0.246916 | 0.068912 | 0.722425 | 0.157413 | 0.006318 | 0.992285 | 0.337 |
| LR-F2W | `C=0.01`, non-converged | 0.246843 | 0.068847 | 0.722455 | 0.159582 | 0.004191 | 0.992285 | 0.605 |
| MLP-F2W | `lr=3e-4, wd=1e-4, dropout=0.1` | 0.247729 | 0.069027 | 0.720347 | 0.156551 | 0.007480 | 0.991931 | 0.727 |
| LR-F2C | `C=10` | 0.245270 | 0.068646 | 0.727594 | 0.163914 | 0.002039 | 0.992285 | **0.289** |
| MLP-F2C | `lr=1e-4, wd=0, dropout=0.1` | 0.246705 | 0.068812 | 0.724550 | 0.160324 | 0.004311 | 0.992427 | 0.747 |
| LR-F3C | `C=10` | 0.245341 | 0.068660 | 0.726894 | 0.163980 | 0.002657 | 0.992356 | 0.402 |
| MLP-F3C | `lr=1e-4, wd=0, dropout=0.1` | 0.246771 | 0.068870 | 0.722965 | 0.159032 | 0.006132 | 0.992285 | 0.484 |
| LGBM-F1 | `leaves=15, min_child=50, iter=363` | 0.244662 | 0.068656 | 0.728692 | 0.161695 | 0.003103 | 0.992073 | 0.989 |
| LGBM-F2C | `leaves=15, min_child=200, iter=208` | 0.244206 | 0.068529 | 0.732640 | 0.165610 | 0.003161 | **0.992568** | 1.058 |
| LGBM-F3C | `leaves=15, min_child=200, iter=175` | **0.244063** | 0.068506 | **0.733491** | 0.166802 | 0.003153 | 0.992144 | 0.748 |
| XGB-F1 | `depth=4, child=5, iter=233` | 0.244472 | 0.068558 | 0.730349 | 0.165670 | 0.002518 | 0.992356 | 1.532 |
| XGB-F2C | `depth=4, child=5, iter=274` | 0.244580 | 0.068593 | 0.729758 | 0.164330 | 0.002718 | 0.992002 | 3.064 |
| XGB-F3C | `depth=6, child=20, iter=115` | 0.244286 | 0.068523 | 0.731633 | 0.167067 | 0.003011 | 0.992144 | 3.253 |
| CAT-F1 | `depth=5, l2=10, iter=398` | 0.244442 | 0.068523 | 0.731189 | 0.166866 | 0.002785 | 0.992285 | 0.653 |
| CAT-F2C | `depth=5, l2=10, iter=246` | 0.244678 | 0.068582 | 0.731344 | 0.165691 | 0.003499 | 0.992427 | 1.112 |
| CAT-F3C | `depth=7, l2=3, iter=216` | 0.244238 | **0.068494** | 0.732962 | **0.168973** | 0.004120 | 0.992498 | 1.196 |
| RF-F1 | `trees=200, depth=20, min_leaf=20` | 0.248713 | 0.068961 | 0.722195 | 0.158810 | 0.006027 | 0.991578 | 5.301 |
| RF-F2C | `trees=200, depth=20, min_leaf=20` | 0.250182 | 0.069100 | 0.720879 | 0.155499 | 0.006613 | 0.990516 | 8.880 |
| RF-F3C | `trees=200, depth=20, min_leaf=20` | 0.250650 | 0.069156 | 0.719090 | 0.155928 | 0.006829 | 0.990728 | 9.046 |

Bold values mark the best observed value in each metric column, with ties also
bold. LGBM-F3C is best on log loss and ROC-AUC; CAT-F3C is best on Brier and
PR-AUC. LGBM-F2C has the highest safe-selection rate. LR-F2C has the lowest recorded
inference latency, although timing differences this small should be remeasured
over repeated runs before making a performance claim.

### Boosting and Random Forest comparison

XGBoost used learning rate 0.05, at most 2,000 histogram-tree rounds,
75-round validation early stopping, and `max_depth ∈ {4,6}` ×
`min_child_weight ∈ {5,20}`. CatBoost used the same learning rate, round limit,
and patience with `depth ∈ {5,7}` × `l2_leaf_reg ∈ {3,10}`. Random Forest used
200 trees and `max_depth ∈ {12,20}` × `min_samples_leaf ∈ {20,100}`, with
square-root feature sampling. All selection used validation log loss, followed
by validation-only temperature calibration.

| Family | Best feature set | Log loss | Brier | ROC-AUC | PR-AUC | Safe selection |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| LightGBM | F3C | **0.244063** | 0.068506 | **0.733491** | 0.166802 | 0.992144 |
| XGBoost | F3C | 0.244286 | 0.068523 | 0.731633 | 0.167067 | 0.992144 |
| CatBoost | F3C | 0.244238 | **0.068494** | 0.732962 | **0.168973** | 0.992498 |
| Random Forest | F1 | 0.248713 | 0.068961 | 0.722195 | 0.158810 | 0.991578 |

### LightGBM controlled grid

All three feature sets used learning rate 0.05, at most 2,000 boosting rounds,
validation-log-loss early stopping with patience 75, and the Cartesian grid
`num_leaves ∈ {15,31,63}` × `min_child_samples ∈ {50,200}`. Test metrics never
participated in model selection. Temperature was fitted on validation logits.

| Features | Leaves | Min child | Iteration | Validation log loss | Test log loss | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| F1 | 15 | 50 | 363 | **0.238977** | 0.244662 | 0.728692 | 0.161695 |
| F2C | 15 | 200 | 208 | 0.239443 | 0.244206 | 0.732640 | 0.165610 |
| F3C | 15 | 200 | 175 | 0.239548 | **0.244063** | **0.733491** | **0.166802** |

F1 won validation log loss but generalized less strongly to the locked test.
The F3C test result is descriptive single-seed evidence, not permission to
retune hyperparameters against the test partition.

## 9. F1 Dataset-Size Comparison: 1,000 vs 20,000 Games

This section compares the same 128-input F1 definition and model families at
two corpus sizes. F2W/F2C training and F3C extraction remain at 1,000 games and
are intentionally not included in the 20,000-game run yet.

| Dataset | Train games | Validation games | Test games | Train rows | Validation rows | Test rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1-1K | 700 | 150 | 150 | 610,669 | 140,846 | 135,657 |
| F1-20K | 14,000 | 3,000 | 3,000 | 12,810,918 | 2,747,881 | 2,742,497 |

### Logistic regression

| Dataset | Selected C | Log loss ↓ | Brier ↓ | ROC-AUC ↑ | PR-AUC ↑ | ECE-10 ↓ | Safe selection ↑ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| F1-1K | 10 | 0.244920 | 0.068596 | 0.729481 | **0.164842** | 0.001861 | 0.992215 |
| F1-20K | 1 | **0.243176** | **0.068036** | **0.731772** | 0.164004 | **0.000596** | **0.992220** |
| 20K − 1K | — | **−0.001744** | **−0.000561** | **+0.002291** | −0.000838 | **−0.001265** | **+0.000005** |

The 20K LR improves log loss, Brier, ROC-AUC, calibration, and slightly safe
selection. PR-AUC is 0.000838 lower, so the larger dataset is not better on
every metric.

### Neural network

| Dataset | Selected configuration | Log loss ↓ | Brier ↓ | ROC-AUC ↑ | PR-AUC ↑ | ECE-10 ↓ | Safe selection ↑ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F1-1K | `lr=1e-4, wd=0, dropout=0.1, batch=2048` | 0.246916 | 0.068912 | 0.722425 | 0.157413 | 0.006318 | 0.992285 |
| F1-20K | `lr=1e-4, wd=0, dropout=0.1, batch=8192` | **0.241721** | **0.067885** | **0.736073** | **0.166885** | **0.001058** | **0.992918** |
| 20K − 1K | — | **−0.005194** | **−0.001027** | **+0.013648** | **+0.009472** | **−0.005260** | **+0.000632** |

The F1 neural network benefits clearly from 20,000 games and then outperforms
the corresponding 20K LR on log loss, Brier, ROC-AUC, PR-AUC, and safe
selection. LR remains faster at inference.

The 1K and 20K corpora have different held-out games, so this is a descriptive
dataset-scale comparison rather than a paired test on identical test rows. A
strict learning-curve experiment would evaluate models trained on nested game
subsets against one shared fixed test set.

## 9. Feature and Architecture Deltas

Positive `Δ log loss` and `Δ Brier` are worse. Negative `Δ ROC-AUC` and
`Δ PR-AUC` are worse.

| Controlled comparison | Δ log loss | Δ Brier | Δ ROC-AUC | Δ PR-AUC | Interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| LR: F2W − F1 | +0.001923 | +0.000251 | −0.007026 | −0.005260 | Wide behavior worsened all four metrics |
| MLP: F2W − F1 | +0.000813 | +0.000115 | −0.002079 | −0.000862 | Wide behavior worsened all four metrics |
| F1: MLP − LR | +0.001996 | +0.000316 | −0.007056 | −0.007428 | LR outperformed MLP on F1 |
| F2W: MLP − LR | +0.000886 | +0.000180 | −0.002108 | −0.003031 | LR outperformed MLP on F2W |
| LR: F2C − F1 | +0.000350 | +0.000050 | −0.001887 | −0.000928 | Compact behavior is much closer than F2W but does not beat LR-F1 |
| MLP: F2C − F1 | **−0.000210** | **−0.000101** | **+0.002125** | **+0.002911** | Compact behavior improves all four MLP metrics |
| F2C: MLP − LR | +0.001435 | +0.000166 | −0.003045 | −0.003590 | LR still outperforms MLP within F2C |

## 10. Completed 20,000-Game Model Comparison

The 20K comparison uses the same seed-17 game split for F1, F2C, and F3C:
14,000 training games, 3,000 validation games, and 3,000 locked-test games.
Every ordered row ID, decision ID, and label was verified identical across the
three feature datasets. Hyperparameters and boosting duration were selected
using validation data; the metrics below are the final locked-test evaluation.

| Model | Selected configuration | Log loss | Brier | ROC-AUC | PR-AUC | ECE-10 | Safe selection |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LR-F1 | `C=1` | 0.243176 | 0.068036 | 0.731772 | 0.164004 | **0.000596** | 0.992220 |
| NN-F1 | `lr=1e-4, wd=0, dropout=0.1` | 0.241721 | 0.067885 | 0.736073 | 0.166885 | 0.001058 | 0.992918 |
| LGBM-F2C | `leaves=15, min_child=200, iter=2000` | 0.240818 | 0.067719 | 0.741008 | 0.170857 | 0.000880 | 0.993037 |
| LGBM-F3C | `leaves=15, min_child=200, iter=1968` | 0.240987 | 0.067750 | 0.740249 | 0.170027 | 0.000926 | **0.993096** |
| CAT-F3C | `depth=7, l2=3, iter=1384` | **0.240590** | **0.067652** | **0.742708** | **0.172780** | 0.000921 | 0.992995 |
| NN-F2C | `lr=1e-3, wd=1e-4, dropout=0.1` | 0.241972 | 0.067948 | 0.735311 | 0.165222 | 0.001921 | 0.992942 |
| NN-F3C | `lr=3e-4, wd=1e-4, dropout=0.1` | 0.242042 | 0.067933 | 0.735206 | 0.166404 | 0.002348 | 0.992795 |

### Executive conclusion

CAT-F3C is the strongest completed 20K model on the four primary prediction
metrics: log loss, Brier, ROC-AUC, and PR-AUC. LGBM-F3C has the highest safe
selection rate, but its advantage over LGBM-F2C and CAT-F3C is very small and
has not yet been tested with game-level confidence intervals.

The 1K experiment was intentionally the broad screening stage: it compared LR,
MLP, LightGBM, XGBoost, CatBoost, and Random Forest deeply enough to choose the
four-model 20K shortlist. The 20K run therefore advanced LR-F1, LGBM-F2C,
LGBM-F3C, and CAT-F3C rather than repeating every family. The later full
18-trial NN-F2C and NN-F3C searches were added as controlled neural feature
ablations using the same search depth as NN-F1.

The neural result is nuanced. NN-F1 improves substantially over LR-F1, showing
that the neural architecture benefits from the larger corpus. However, adding
F2C or F3C does not improve that NN: NN-F2C and NN-F3C both have worse log
loss, Brier, and ROC-AUC than NN-F1. F3C improves NN PR-AUC relative to F2C,
but still trails NN-F1 slightly. In contrast, the tree models exploit the
additional behavioral/strategic inputs effectively, with CAT-F3C producing the
best overall locked-test result.

Differences remain single-seed observations. No further model or
hyperparameter choices should be made from this locked test table. The next
research step is game-level bootstrap confidence intervals and repeated split
seeds, not additional tuning against these test results.

## 11. CAT-F3C Versus the Existing CLI Houou Baseline

This comparison replays the same 3,000 locked-test games and calls
`analyze_defense_candidate()` for every candidate-target row. It therefore
measures the real `houou_cheat_sheet_heuristic_v1` shown by the CLI, including
its public honor-copy rule, Suji midpoint, One Chance multiplier, and Dora
multiplier. All 2,742,497 row IDs aligned exactly with the CAT-F3C artifact.

| Predictor | Log loss | Brier | ROC-AUC | PR-AUC | ECE-10 | Safe selection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CLI Houou heuristic | 0.291440 | 0.072097 | 0.631378 | 0.104421 | 0.035182 | 0.989448 |
| CAT-F3C | **0.240590** | **0.067652** | **0.742708** | **0.172780** | **0.000921** | **0.992995** |
| CAT change | -0.050849 | -0.004445 | +0.111330 | +0.068359 | -0.034260 | +0.003546 |

CAT reduces log loss by 17.45% and Brier error by 6.17% relative to the CLI
heuristic. In 2,000 paired bootstrap samples that resample whole games, the
baseline-minus-CAT improvement is 0.05085 for log loss (95% CI 0.04965 to
0.05202) and 0.004445 for Brier (95% CI 0.004297 to 0.004585). Both intervals
are comfortably above zero. CAT also increases PR-AUC by about 65% relative
to the baseline value and makes 1,011 fewer dangerous minimum-risk selections
(1,997 instead of 3,008 across 285,072 decisions).

This is a large and statistically clear improvement on this test split, not a
tiny metric fluctuation. The largest practical weakness of the heuristic is
visible in non-Genbutsu discrimination: its ROC-AUC is only 0.5284 there,
close to random ranking. Its ECE also shows strong underprediction; rows below
10% predicted danger average 3.24% prediction but 7.18% observed deal-in.

The comparison is intentionally against the exact uncalibrated CLI output.
CAT uses a temperature fitted only on validation data. This is fair for the
deployed baseline question (what users currently see), but it combines gains
from richer ranking and calibration. ROC-AUC and PR-AUC are unaffected by
temperature calibration and still show large CAT gains. This heuristic is an
extended Houou-derived baseline, not a literal reproduction of every number
in the source cheat sheet.

## 12. Artifact Locations

| Experiment family | Result file |
| --- | --- |
| F1 1,000-game | `mahjong-commentator/training/artifacts/f1v2_1000_seed17/results.json` |
| F2W 1,000-game | `mahjong-commentator/training/artifacts/f2_1000_seed17/results.json` |
| F2C 1,000-game | `mahjong-commentator/training/artifacts/f2c_1000_seed17/results.json` |
| F3C 1,000-game | `mahjong-commentator/training/artifacts/f3c_1000_seed17/results.json` |
| LGBM-F1 1,000-game | `mahjong-commentator/training/artifacts/lgbm_f1_1000_seed17/results.json` |
| LGBM-F2C 1,000-game | `mahjong-commentator/training/artifacts/lgbm_f2c_1000_seed17/results.json` |
| LGBM-F3C 1,000-game | `mahjong-commentator/training/artifacts/lgbm_f3c_1000_seed17/results.json` |
| XGBoost F1/F2C/F3C | `mahjong-commentator/training/artifacts/xgb_{f1,f2c,f3c}_1000_seed17/results.json` |
| CatBoost F1/F2C/F3C | `mahjong-commentator/training/artifacts/cat_{f1,f2c,f3c}_1000_seed17/results.json` |
| Random Forest F1/F2C/F3C | `mahjong-commentator/training/artifacts/rf_{f1,f2c,f3c}_1000_seed17/results.json` |
| F1 20,000-game | `mahjong-commentator/training/artifacts/f1v2_20000_seed17/results.json` |
| LGBM-F2C 20,000-game | `mahjong-commentator/training/artifacts/lgbm_f2c_20000_seed17/results.json` |
| LGBM-F3C 20,000-game | `mahjong-commentator/training/artifacts/lgbm_f3c_20000_seed17/results.json` |
| CAT-F3C 20,000-game | `mahjong-commentator/training/artifacts/cat_f3c_20000_seed17/results.json` |
| NN-F2C 20,000-game | `mahjong-commentator/training/artifacts/nn_f2c_20000_seed17/results.json` |
| NN-F3C 20,000-game | `mahjong-commentator/training/artifacts/nn_f3c_20000_seed17/results.json` |
| CLI Houou baseline versus CAT-F3C | `mahjong-commentator/training/artifacts/houou_baseline_20000_seed17/results.json` |

## 13. Known Limitations

- Most model-to-model comparisons remain single-seed observations. The CLI
  baseline versus CAT-F3C comparison has a paired whole-game bootstrap
  interval, but still uses only split seed 17.
- F2W contains 742 additional sparse inputs and may require more games or a
  sequence-specific architecture.
- The selected F2W LR fit reached the SAGA iteration limit.
- Test metrics are descriptive for the already-selected models. Do not choose
  new hyperparameters from this test table.
- F2C is a completed single-seed pilot. Its small improvement over MLP-F1 needs
  repeated seeds or a larger controlled run before it supports a research claim.
