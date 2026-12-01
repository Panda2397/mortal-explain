# Tenpai Model Pre-Implementation and Training Plan

Status: **Proposal — approval required before implementation or training**  
Created: 2026-11-29  
Category: **Tenpai**

This is the persistent source of truth for the proposed tenpai model. No
tenpai extraction, training, or test evaluation should begin until Section 16
is approved.

## 1. Objective and relationship to danger

Predict one target opponent's readiness from observable information:

```text
P(target is structurally in tenpai | observable decision-time state)
```

This differs from the completed danger target:

```text
P(target can legally Ron candidate | target has accepted Riichi, state)
```

The eventual factorized risk is intended to be:

```text
P(legal Ron on candidate | state)
  = P(Tenpai | state) × P(legal Ron on candidate | Tenpai, state)
```

The current Riichi-only danger model must not automatically be used as the
second factor for Damaten/open hands; their waits, yaku, and behavior differ.
A later general conditional-danger experiment is required.

## 2. Sampling unit and Riichi policy

Use one **decision-target state**, not one candidate tile:

```text
one game × one round × one pre-discard decision × one target opponent
```

Candidate, Genbutsu, Suji, Kabe, and candidate danger are irrelevant because
the target's tenpai status is identical for every candidate at that instant.

Take the snapshot immediately before every historical `dahai`, using the same
`FullInformationReplay.apply()` boundary as danger extraction. For every
decision, create one row per other opponent.

Proposed Riichi policy:

- Train and evaluate the learned model primarily on non-Riichi targets.
- Override `P(Tenpai) = 1.0` after a legal Riichi declaration/acceptance.
- Report Riichi rows only as a deterministic audit. Including them in primary
  metrics would let the Riichi flag create easy positives and inflate results.

## 3. Existing functions to reuse

No Mahjong rules should be duplicated.

| Component | Reuse |
| --- | --- |
| `build_manifest()` | Exact deduplication and 70/15/15 complete-game split |
| `load_events()` | Raw MJAI parsing |
| `FullInformationReplay` | Chronological hands, melds, rivers, calls, Riichi, scores, and rounds |
| `public_decision()` | Observable pre-discard snapshot; extend narrowly only if audited fields are absent |
| `calculate_shanten()` | Hidden-hand structural-tenpai label |
| `tile_to_index()` | Fixed 34-type encoding |
| Existing F2C helpers | Share target behavioral summaries; do not copy implementations |
| Existing F3C helpers | Share score/placement logic if T3 is approved |
| `training.modeling.evaluate` | Metrics and validation-only calibration |

Raw games remain in `datasets/raw_20000/`. Tenpai outputs must use separate
directories and never overwrite danger datasets or artifacts.

## 4. Proposed files and architecture

```text
raw MJAI -> FullInformationReplay
              |-- observable snapshot -> tenpai features
              `-- hidden target hand -> tenpai label (training only)
          -> split Parquet -> train_tenpai.py -> artifacts
```

| Proposed file | Responsibility |
| --- | --- |
| `training/tenpai_extraction/features.py` | Observable T1/T2/T3 builders |
| `training/tenpai_extraction/labels.py` | Hidden structural-tenpai label only |
| `training/tenpai_extraction/schema.py` | Versioned Arrow schemas |
| `training/extract_tenpai_features.py` | Streaming extraction CLI |
| `training/train_tenpai.py` | Encoding, model selection, calibration, evaluation |
| `training/evaluate_tenpai_baseline.py` | Historical heuristic on identical rows |
| `datasets/tenpai/implementation_progress.md` | Post-approval progress record |
| `datasets/tenpai/model_metrics.md` | Tenpai-only results ledger |

## 5. Reconstruction and label timing

For every complete game:

1. Reset all state at each `start_kyoku`.
2. Apply draws, discards, calls, kans, Dora, Riichi, and round transitions in
   chronological order.
3. Immediately before a `dahai`, build the observable actor snapshot.
4. Create one row for each other target opponent.
5. From the hidden target hand and current meld count, compute structural
   shanten at that same instant.
6. Label 1 exactly when shanten equals zero; otherwise label 0.

No current discard, future draw, later Riichi, win, or round outcome may enter
the row.

## 6. Ground truth

Recommended primary label:

```text
label_structural_tenpai = int(
    calculate_shanten(target_hand, target_meld_count) == 0
)
```

This includes closed Damaten, open structural tenpai, furiten tenpai, and
no-yaku structural tenpai. Furiten/yaku affect legal Ron, not structural
tenpai. If “legal-Ron-ready” is needed, store it as a separate audited label
and never silently substitute it for structural tenpai.

Riichi tenpai is retained for audit but excluded from primary learned-model
metrics under the recommended override policy.

## 7. Proposed cumulative features

Widths and fields must be frozen only after a 20K read-only audit.

### T1 — Compact public progression

- Turn and global discard number.
- Target discard count, open-meld count, and publicly derivable concealed size.
- Meld-type counts: Chi, Pon, open/closed/added Kan.
- Target tedashi/tsumogiri counts and 34-type histograms.
- Recent-six suit, terminal/honor, tsumogiri, repetition, and run summaries.
- Dora indicators and public 34-type visible counts.
- Round wind, target seat wind/dealer, and other Riichi pressure.

### T2 — Ordered behavior and calls

T1 plus fixed-width ordered target discards, presence and tedashi/tsumogiri
masks, call timing, meld tile/type summaries, pre/post-call counts, and recent
behavior transitions. Implement only if audit evidence supports order beyond
T1 compact summaries; explicitly handle sequence overflow.

### T3 — Strategic context

T2 (or T1 if T2 is rejected) plus public scores, actor/target placements and
ties, score gaps, kyoku, honba, kyotaku, dealer state, and Riichi pressure.

Approved implementation freezes T3 as T2 plus four actor-relative public
scores; actor/target placement and tie flags; target-minus-actor score; nearest
gaps above/below with explicit missing flags; actor dealer state; kyoku, honba,
and kyotaku. All values are captured from the same pre-discard public snapshot.

For 20K scaling, reuse the corresponding 1K validation-selected NN
configuration. Stream all rows rather than constructing a dense full-corpus
matrix. This is a resource implementation decision, not row subsampling.

## 8. Forbidden model inputs

- Target concealed hand, actual shanten, tenpai label, waits, hidden yaku, or
  hidden furiten.
- Future actions, draws, Riichi, wins, scores, or round result.
- Current historical actual discard.
- Candidate tile or any candidate danger feature/prediction.
- Game/row IDs, split key, or source filename.

Use an explicit allowlist and automated leakage assertions.

## 9. Split, rows, and storage

Reuse the danger seed-17 manifest:

| Split | Complete games | Purpose |
| --- | ---: | --- |
| Train | 14,000 | Fit parameters |
| Validation | 3,000 | Select configuration, early stopping, calibration |
| Locked test | 3,000 | One final evaluation |

Partitioning and leakage control are measured in complete games. Optimization
batch size is measured in decision-target rows. All rounds and adjacent turns
from one game remain in one split.

```text
datasets/processed/tenpai_t1_20000/
  manifest.parquet
  extraction_summary.json
  invalid_games.jsonl
  train/part-*.parquet
  validation/part-*.parquet
  test/part-*.parquet
```

Keep natural prevalence initially. Any weighting/undersampling policy must be
selected using train/validation only; test remains untouched.

## 10. Baselines and models

1. Constant training-prevalence probability.
2. Existing turn-and-call Houou heuristic in `_interpolated_open_tenpai()`.
3. Logistic regression on T1.
4. CatBoost on T1, preselected because it won the danger experiment—not from
   tenpai test results.
5. Optional 18-configuration neural grid if compute permits.
6. T2/T3 controlled ablations only after T1 validation.

The constant is an **empirical historical-state baseline**: fit one probability
from the training rows as `training tenpai labels / training rows`, then apply
that unchanged probability to every validation/test row. For the 1K extraction
the training value is 87,096 / 990,066 = 8.7970%. It is distinct from the
Houou baseline, which varies its probability using turn and open-call count.

## 11. Metrics

Primary: log loss, Brier score, ECE-10, and calibration table/plot.  
Secondary: ROC-AUC and PR-AUC with prevalence.

Required subgroups:

- Closed versus open non-Riichi target.
- Early/middle/late turn.
- Open-meld-count buckets.
- Dealer versus non-dealer.
- Riichi override audit, reported separately.

Use paired whole-game bootstrap intervals when comparing the learned model
with the heuristic because consecutive rows are correlated.

## 12. Leakage and locked-test policy

- Deduplicate/split before extracting rows.
- Fit preprocessing and vocabularies on training only.
- Use validation only for model choice, early stopping, and calibration.
- Evaluate predeclared selected configurations on locked test once.
- Verify identical row IDs/labels across T1/T2/T3.
- Never choose a new feature or model because it improves test results.

## 13. Tests required before training

- Closed noten, Damaten, and Riichi fixtures.
- Open noten/tenpai after Chi, Pon, and each Kan type.
- Ordinary, Chiitoitsu, and Kokushi structural tenpai where legal.
- Calls update concealed count and shanten correctly.
- Multiple rounds fully reset state.
- Red-five and four-copy inventory boundaries.
- Current/future actions absent from features.
- Game-level split integrity.
- Riichi exclusion plus deterministic 1.0 override.
- Exact T1/T2/T3 row/label alignment.
- Small hand-audited extraction and smoke-model artifact reload.

## 14. Edge cases and limitations

- Full-information logs are required for labels.
- Structural tenpai is not legal-Ron readiness.
- Adjacent turns are correlated; row count is not independent sample count.
- Houou behavior may not transfer to other skills/rulesets.
- Call/Kan concealed-count handling requires explicit audit.
- A target can move into and out of tenpai; every timed state remains valid.
- Strategic features may encode corpus-specific style.
- The historical heuristic is aggregate and uncalibrated per state.

## 15. Milestones

- [ ] Approve Section 16.
- [x] Create `tenpai/implementation_progress.md` after approval.
- [ ] Audit 20K prevalence, constants, sequence maxima, calls, and subgroups.
- [x] Freeze initial T1 pilot schema and structural-tenpai label.
- [ ] Add hand-audited real-game fixtures.
- [x] Implement shared observable features and separate hidden labels.
- [x] Extract/review the 1,000-game T1 dataset.
- [x] Train the 1,000-game T1 pilot (constant, Houou, LR, LightGBM; CatBoost
  unavailable in the active environment).
- [x] Complete the 18-trial NN-T1 validation search and locked-test evaluation.
- [ ] Compare constant, heuristic, LR-T1, and CAT-T1 on validation.
- [ ] Predeclare approved 20K configurations.
- [ ] Extract approved aligned 20K feature sets.
- [ ] Train and open locked test once.
- [ ] Compute paired whole-game intervals.
- [ ] Record final tenpai metrics and deployment limitations.
- [ ] Plan general conditional danger before combining probabilities.

## 16. Unresolved questions requiring approval

1. Approve **structural tenpai (`shanten == 0`)** as the primary label?
   Recommendation: yes; keep legal-Ron readiness separate.
2. Exclude Riichi targets from learned metrics and override them to 1.0?
   Recommendation: yes.
3. Sample every pre-discard decision rather than once per target turn/round?
   Recommendation: yes, with game splitting/bootstrap.
4. Start with T1 on 1,000 games before T2/T3 or 20K?
   Recommendation: yes.
5. Initially compare constant, heuristic, LR, and CatBoost?
   Recommendation: yes; defer NN until labels are audited.
6. Make T2 conditional on evidence from the 20K audit?
   **Approved for the 1K controlled ablation after NN-T1 completes.** Audit the
   1K sequence width first and preserve exact T1 row/label alignment.
7. Keep T3 as a later controlled ablation?
   Recommendation: yes.
8. Reuse the exact seed-17 14K/3K/3K danger split?
   Recommendation: yes.
9. Predeclare 20K configurations after the 1K pilot before opening test?
   Recommendation: yes.

## 17. Recommended approval

Approve recommendations 1–9. The next work would be creation of progress
tracking, a read-only 20K audit, and fixtures—not immediate production training
or locked-test access.
