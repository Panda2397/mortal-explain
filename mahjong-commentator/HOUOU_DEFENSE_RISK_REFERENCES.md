# Houou Defense Risk: Percentages and References

This document describes the heuristic percentage shown by `interact.cli` under the `defense` command. It records every numeric input, its local source, and how the program combines the values.

## Important interpretation

The displayed percentage is an **uncalibrated Houou-derived estimate**, not a directly measured probability for the exact discard decision.

The model uses:

```text
estimated deal-in probability
    = estimated opponent tenpai probability
      × estimated tile danger conditional on tenpai
      × applicable danger modifiers
```

For example:

```text
Opponent has one open meld on turn 8: 27% tenpai
Candidate is an unsuji 4:             8% danger if tenpai

Estimated deal-in risk = 0.27 × 0.08 = 0.0216 = 2.16%
Displayed value = 2.2%
```

This factorization is an implementation choice. The source repository does not contain a calibrated model that directly estimates `P(deal-in | discard candidate, complete visible state)`.

## Local source files

The statistics and interpretations were inspected from:

- `houou-statistics/Cheat Sheet.pdf`
- `houou-statistics/Cheat Sheet.pptx` — editable source corresponding to the one-page PDF.
- `houou-statistics/Houou statistics compiled.xlsx`
- Workbook sheet `Open Tenpai`
- Workbook sheet `Wait Distribution`
- Workbook sheet `Riichi Tile`
- Workbook sheet `Sotogawa`
- Workbook sheet `Dora Danger`
- `houou-statistics/results/OpenTenpai.csv`
- `houou-statistics/results/WaitDistribution.csv`
- `houou-statistics/results/DorasobaDanger.csv`
- `houou-statistics/analyzers/open_tenpai.py`
- `houou-statistics/analyzers/wait_distribution.py`
- `houou-statistics/analyzers/dorasoba_danger.py`
- `houou-statistics/HOUOU_STATISTICS_REVIEW.md`

The implementation is in `mahjong-commentator/evaluator/defend.py` under the model identifier `houou_cheat_sheet_heuristic_v1`.

## Opponent tenpai probability

### Published cheat-sheet table

The cheat sheet section **“3a. Open Tenpai Chance”** gives the following table. The same material is developed in workbook sheet `Open Tenpai` and generated from `results/OpenTenpai.csv` by `analyzers/open_tenpai.py`.

| Turn | 0 calls | 1 call | 2 calls | 3 calls |
|---:|---:|---:|---:|---:|
| 4 | 1% | 7% | 28% | 77% |
| 8 | 4% | 27% | 53% | 88% |
| 12 | 12% | 46% | 69% | 92% |
| 16 | 19% | 55% | 73% | 91% |

Definitions:

- `0 calls` includes closed non-riichi hands and therefore acts as a dama-tenpai base rate.
- `1–3 calls` means the opponent's number of meld calls as tracked from the replay.
- An opponent who has declared riichi is assigned 100% structural tenpai rather than using this table.
- The analyzer stops collecting the open-tenpai population once any riichi occurs.

### How `OpenTenpai` calculates the percentages

At each observed turn, `open_tenpai.py` reconstructs the opponent's concealed hand from the complete log and evaluates:

```text
structural tenpai = calculateMinimumShanten(concealed_hand) <= 0

tenpai probability for a cell
    = number of structurally tenpai observations in the cell
      / total observations in the cell
```

The CSV contains many more conditioned tables for honitsu, yakuhai, call type, kan, tedashi, dora discard, joint drops, and consecutive tsumogiri. The current CLI uses only the cheat sheet's general turn/call table because it is the subset for which the live parser reliably exposes matching inputs.

### Interpolation used between published turns

For turns between 4, 8, 12, and 16, the implementation linearly interpolates within the same call-count column:

```text
p(turn) = p(lower_turn)
          + (turn - lower_turn) / (upper_turn - lower_turn)
            × (p(upper_turn) - p(lower_turn))
```

Examples:

| State | Calculation | Result |
|---|---|---:|
| Turn 6, 0 calls | `1% + 2/4 × (4% - 1%)` | 2.5% |
| Turn 6, 1 call | `7% + 2/4 × (27% - 7%)` | 17.0% |
| Turn 10, 2 calls | `53% + 2/4 × (69% - 53%)` | 61.0% |
| Turn 14, 3 calls | `92% + 2/4 × (91% - 92%)` | 91.5% |

Turns earlier than 4 currently use the turn-4 value. Turns later than 16 use the turn-16 value. This clamping is an implementation choice, not an additional Houou statistic.

## Conditional tile danger given a tenpai opponent

### Turn-8 base table

The cheat sheet section **“1a. Deal-in rates vs Tenpai opponent”** provides the base danger values used by the implementation.

#### Unsuji suited tiles

| Candidate rank | Category | Danger if opponent is tenpai |
|---:|---|---:|
| 1 or 9 | terminal | 14% |
| 2 or 8 | 2/8 | 9% |
| 3 or 7 | 3/7 | 10% |
| 4, 5, or 6 | middle | 8% |

These values are applied symmetrically across manzu, pinzu, and souzu.

#### Full-suji suited tiles

| Candidate rank | Category | Danger if opponent is tenpai |
|---:|---|---:|
| 1 or 9 | suji terminal | 6% |
| 2 or 8 | suji 2/8 | 2% |
| 3 or 7 | suji 3/7 | 4% |
| 4, 5, or 6 | suji middle | 5% |

The CLI's existing structural code distinguishes:

- `full`: every applicable ryanmen side is supported by the opponent's safe tiles;
- `partial`: only one applicable side of a middle tile is supported;
- `none`: no applicable suji protection.

For partial suji, the model uses the midpoint of the unsuji and full-suji percentages:

| Rank | Unsuji | Full suji | Partial-suji midpoint used |
|---:|---:|---:|---:|
| 4, 5, or 6 | 8% | 5% | 6.5% |

Partial-suji midpoint is an implementation approximation. It is not a separate published cell in the cheat sheet.

### Honors

The cheat sheet gives:

| Honor visibility | Danger if opponent is tenpai |
|---|---:|
| Fresh honor | 3% |
| Honor discarded once | 2% |

The implementation currently extends this series as follows:

| Publicly visible copies | Value used | Provenance |
|---:|---:|---|
| 0 | 3% | Cheat sheet |
| 1 | 2% | Cheat sheet |
| 2 | 1% | Implementation extrapolation |
| 3 or more | 0% | Structural approximation; exceptional waits such as kokushi are not modelled |

Therefore the 1% and 0% honor values must not be described as directly published Houou percentages.

## Genbutsu

If the candidate is in the opponent's own river, or has visibly passed after that opponent's accepted riichi, the model assigns:

```text
conditional ron danger = 0%
```

This is a rules-based result for that opponent's current locked riichi hand, not an empirical Houou percentage. Red and ordinary fives are normalized to the same structural tile.

For a non-riichi opponent, a tile in their earlier river is treated as genbutsu by the current implementation. This corresponds to permanent furiten if their present wait still includes that tile, but a non-riichi hand can change waits later. The displayed value is therefore only an immediate-state estimate.

## One chance

The cheat sheet states:

> One chance is -50% early game, -75% mid game, and -90% late game.

The implementation converts these reductions into multipliers:

| Turn range used | Cheat-sheet reduction | Multiplier used |
|---:|---:|---:|
| Turn 1–6 | −50% | `0.50` |
| Turn 7–11 | −75% | `0.25` |
| Turn 12+ | −90% | `0.10` |

Example:

```text
turn-8 unsuji 4 danger = 8%
one-chance multiplier  = 0.25
adjusted danger        = 8% × 0.25 = 2%
```

Important limitation: no matching one-chance analyzer or result CSV was found in `houou-statistics`. The text exists in the cheat sheet, but its original sample and calculation cannot be reproduced from the checked-in analyzer code. The model exposes it as a heuristic factor for this reason.

## Kabe

The CLI detects kabe when all four copies of a tile required by a candidate's local sequence pattern are visible. It reports which sequence pattern is blocked.

No numeric kabe percentage was found in the Houou analyzer results. Consequently:

```text
kabe numeric multiplier = none
```

Kabe changes the displayed structural evidence but does not currently reduce the numeric percentage. Assigning a reduction without new log analysis would invent a statistic.

## Dora and dorasoba

Workbook sheet `Dora Danger` and the cheat sheet summarize `DorasobaDanger.csv` as:

| Candidate relation | Against riichi | Against open hand |
|---|---:|---:|
| Candidate is dora | +50% danger | +80% danger |
| Candidate is adjacent to dora | +30% danger | +50% danger |
| Candidate is two ranks from dora | +10% danger | +10% danger |

The implementation uses the corresponding multipliers:

| Relation | Riichi multiplier | Non-riichi/open multiplier |
|---|---:|---:|
| Dora | `1.50` | `1.80` |
| Same-suit distance 1 | `1.30` | `1.50` |
| Same-suit distance 2 | `1.10` | `1.10` |

Dora tiles are derived from every currently visible dora indicator. The original `DorasobaDanger` analyzer states that it used only the original dora, so applying the multiplier to later kan dora is a deliberate generalization by the commentator.

## Complete calculation examples

### Example A: one-call opponent, turn 8, unsuji 4

```text
tenpai probability = 27%
conditional danger = 8%
deal-in estimate    = 27% × 8%
                    = 2.16%
displayed           = 2.2%
```

### Example B: riichi opponent, full-suji 2

```text
tenpai probability = 100%
conditional danger = 2%
deal-in estimate    = 100% × 2%
                    = 2.0%
```

### Example C: two-call opponent, turn 10, one-chance unsuji 5

```text
turn-10 two-call tenpai
    = 53% + 2/4 × (69% - 53%)
    = 61%

base conditional danger = 8%
one-chance multiplier    = 0.25
adjusted danger          = 2%

deal-in estimate = 61% × 2% = 1.22%
displayed        = 1.2%
```

### Example D: riichi opponent, unsuji dora 3

```text
tenpai probability      = 100%
unsuji 3 danger         = 10%
dora multiplier         = 1.50
adjusted danger         = 15%
estimated deal-in risk  = 15.0%
```

### Example E: genbutsu against riichi

```text
tenpai probability      = 100%
conditional ron danger  = 0%
estimated deal-in risk  = 0%
```

## Percentages not currently included

The current number does not yet incorporate:

- riichi declaration-tile relative danger from `Riichi Tile`;
- sotogawa and ordered joint-drop multipliers;
- opponent yaku/value or expected deal-in loss;
- safe-tile timing other than river/post-riichi genbutsu;
- temporary furiten;
- multiple-opponent dependence;
- a numerical kabe adjustment;
- honitsu/yakuhai/call-type/tedashi-specific open-tenpai tables;
- confidence intervals or cell sample sizes;
- direct candidate-discard trial denominators.

These should be implemented from raw log-level observations before calling the displayed number a calibrated probability.

## CLI fields

Detailed `defense TILE` output exposes:

| Field | Meaning |
|---|---|
| `tenpai` | Riichi certainty or interpolated turn/call prior |
| `danger-if-tenpai` | Candidate's adjusted conditional danger |
| `Estimated deal-in` | Product of the preceding two values |
| `Basis` | Musuji/suji/honor/genbutsu category and tenpai source |
| `calls` | Opponent meld count used in the tenpai table |
| `Houou heuristic, not calibrated` | Required interpretation warning |

The serialized candidate evidence stores the same information under:

```text
candidate.defense.opponents[].risk_estimate
```

including the model name, raw probabilities, factors, and limitations.
