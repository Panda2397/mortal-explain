# Defensive Model Evaluation

Category: **Danger**

## 1. Objective

Evaluate whether a neural network can predict tile-specific
deal-in risk more accurately than traditional statistical
methods in Riichi Mahjong.

The proposed models are:

- B0: Published historical statistics (Aviary's Cheat Sheet)
- B1: Logistic regression
- M1: Neural network (MLP)

All models should be evaluated on the same unseen test games.

## 2. Dataset Splitting

Split the Houou dataset into three independent subsets:

| Dataset    | Proportion | Purpose                |
| ---------- | ---------: | ---------------------- |
| Training   |        70% | Train model parameters |
| Validation |        15% | Tune hyperparameters   |
| Testing    |        15% | Final model evaluation |

Important requirements:

- Split by complete games, not individual discard samples.
- All trained models should use the same training dataset.
- All models should use the same testing dataset.
- Prevent information leakage between datasets.
- Avoid overlap between test games and games used to
  construct the published historical baseline.

## 3. Ground Truth Generation

Unlike shanten and ukeire, deal-in probability cannot be
calculated exactly from observable game information.

However, historical replays contain opponents' concealed
hands, which can be reconstructed to determine their
actual winning tiles.

For every legal discard candidate against a target opponent:

- Label = 1: The opponent can legally ron the candidate.
- Label = 0: The opponent cannot legally ron the candidate.

Legal ron validation must account for:

- Winning hand structure
- Yaku requirements
- Furiten
- Relevant game rules

Initially, restrict the analysis to Riichi opponents,
since their tenpai status is known.

Opponent concealed hands must only be used for generating
ground-truth labels, never as model input.

### Example

Suppose an opponent has a 2m–5m wait without furiten.

| Candidate | Historical |  LR |  NN | Ground Truth |
| --------- | ---------: | --: | --: | -----------: |
| 1m        |         8% |  6% |  3% |            0 |
| 2m        |         9% | 12% | 18% |            1 |
| 5m        |        14% | 16% | 25% |            1 |
| 7p        |         6% |  8% |  4% |            0 |
| 9s        |         8% |  5% |  2% |            0 |

These predictions are illustrative.

The models are evaluated based on how accurately their
predictions correspond to the ground-truth labels across
many historical game situations.

## 4. Evaluation Metrics

### 4.1 Brier Score

Measures the mean squared error between predicted
probabilities and actual binary outcomes.

$$
BS = \frac{1}{N}\sum_{i=1}^{N}(p_i-y_i)^2
$$

Where:

- N: Number of test samples
- p_i: Predicted deal-in probability
- y_i: Ground-truth label (0 or 1)

Lower Brier score indicates better probability prediction.

Example:

If the predicted risk is 20% and the tile is dangerous:

$$
(0.2-1)^2 = 0.64
$$

If the tile is safe:

$$
(0.2-0)^2 = 0.04
$$

Brier score is particularly important because the predicted
probabilities may later be used for EV calculations.

### 4.2 Log Loss

Measures probability prediction error while heavily
penalizing incorrect and overconfident predictions.

$$
LL = -\frac{1}{N}\sum_{i=1}^{N}
[y_i\log(p_i)+(1-y_i)\log(1-p_i)]
$$

Lower is better.

Probabilities may require numerical clipping to avoid
calculating log(0).

#### 4.2.1 How the model's percentage becomes test log loss

The model produces one probability for each candidate-target row:

```text
p = P(the accepted-Riichi target can legally Ron this candidate tile
      | observable decision-time information)
```

Offline replay supplies the corresponding binary ground truth:

- `y = 1`: that target's hidden hand was waiting on the candidate and neither
  permanent nor Riichi furiten prevented Ron.
- `y = 0`: that target could not legally Ron the candidate.

Hidden hands are used only to construct `y`; they are never model inputs. The
label does **not** mean that the historical player actually discarded the tile
or that an observed deal-in occurred. Every legal candidate is evaluated,
including counterfactual candidates that were not historically selected.

For one row, the contribution is:

```text
if y = 1:  row loss = -log(p)
if y = 0:  row loss = -log(1 - p)
```

Examples using natural logarithms:

| Ground truth | Predicted danger | Row log loss | Interpretation |
| ---: | ---: | ---: | --- |
| 1 | 90% | 0.105 | Correct and confident |
| 1 | 10% | 2.303 | Incorrect and confident |
| 0 | 10% | 0.105 | Correct and confident |
| 0 | 90% | 2.303 | Incorrect and confident |
| 0 or 1 | 50% | 0.693 | Uncertain |

The final test log loss is the arithmetic mean of these row losses over all
locked-test candidate-target rows. For CAT-F3C, 2,742,497 probabilities were
matched one-to-one with 2,742,497 labels, producing test log loss 0.240590.
The CLI Houou heuristic was evaluated on the identical rows and produced
0.291440. Lower is better, so CAT's probabilities assign more probability to
the true class on average.

Log loss evaluates each candidate probability independently. It is different
from the safe-selection metric: safe selection first chooses the minimum-risk
candidate within each discard decision, then checks whether that chosen row's
label is zero.

### 4.3 ROC-AUC

Measures the model's ability to distinguish dangerous
tiles from safe tiles across different classification
thresholds.

- 1.0: Perfect discrimination
- 0.5: Random discrimination
- Higher is better

ROC-AUC evaluates ranking ability rather than the accuracy
of the predicted probabilities themselves.

### 4.4 PR-AUC

Measures the relationship between precision and recall
when identifying dangerous tiles.

$$
Precision = \frac{TP}{TP+FP}
$$

$$
Recall = \frac{TP}{TP+FN}
$$

PR-AUC is particularly useful because dangerous tiles
represent a minority of all discard candidates.

Higher is better.

### 4.5 Probability Calibration

Evaluates whether predicted probabilities correspond
to actual observed frequencies.

For example, if a model predicts approximately 10%
danger for 1,000 discard candidates, approximately
100 of those candidates should actually be dangerous.

| Average Predicted Risk | Actual Dangerous Rate |
| ---------------------- | --------------------: |
| 5%                     |                  5.2% |
| 10%                    |                 10.4% |
| 15%                    |                 14.8% |
| 20%                    |                 19.5% |

The above represents a well-calibrated model.

Calibration can be visualized using a reliability diagram:

- X-axis: Average predicted probability
- Y-axis: Observed dangerous-tile frequency
- Ideal model: y = x

Calibration is important for expected value calculations.

### 4.6 Safe Discard Selection Rate

Measures practical defensive performance.

For every test decision:

1. Generate all legal discard candidates.
2. Predict the danger of each candidate.
3. Select the candidate with the lowest predicted risk.
4. Check whether the selected candidate is actually safe.

$$
SSR = \frac{N_{safe\ selections}}{N_{decisions}}
$$

Higher is better.

Example:

| Model               | Decisions | Dangerous Selections | Safe Rate |
| ------------------- | --------: | -------------------: | --------: |
| Historical          |     10000 |                  320 |     96.8% |
| Logistic Regression |     10000 |                  260 |     97.4% |
| Neural Network      |     10000 |                  190 |     98.1% |

These results are hypothetical.

This metric evaluates immediate defensive safety,
not overall discard quality or offensive potential.

### 4.7 Evaluation Without Genbutsu

Genbutsu tiles are deterministically safe against
the corresponding opponent.

Including too many Genbutsu samples may inflate
model performance.

Therefore, conduct separate evaluations:

- All legal discard candidates
- Non-Genbutsu candidates only
- Decisions without available Genbutsu

Apply the same deterministic safety override to
all models for a fair comparison.

### 4.8 Inference Latency

Measure the computational cost of each model.

Possible measurements:

- Average inference time per candidate
- Average inference time per decision
- Feature extraction time
- Model size
- Training time

This evaluates whether the model is suitable for
interactive Mahjong analysis.

## 5. Training Dataset Size Experiment

Investigate how the amount of training data affects
model performance.

Train logistic regression and neural networks using
different numbers of games.

| Experiment | Training Games |
| ---------- | -------------: |
| E1         |            100 |
| E2         |           1000 |
| E3         |          10000 |
| E4         |          50000 |
| E5         |         100000 |

All experiments should use the same fixed validation
and testing datasets.

### Example Results

| Training Games | LR Brier Score | NN Brier Score |
| -------------- | -------------: | -------------: |
| 100            |          0.085 |          0.095 |
| 1000           |          0.074 |          0.077 |
| 10000          |          0.068 |          0.062 |
| 50000          |          0.065 |          0.055 |
| 100000         |          0.064 |          0.052 |

These results are hypothetical.

The experiment investigates:

- Whether additional training data improves performance.
- Whether neural networks benefit more from larger datasets.
- Whether logistic regression performs better with limited data.
- Whether model performance eventually saturates.

Repeat experiments using multiple random seeds or
training subsets to reduce the effect of sampling variation.

## 6. Feature Comparison Experiment

Compare models using different sets of input features.

### Basic Features

- Genbutsu
- Suji
- Kabe
- One Chance
- Visible tile counts
- Tile rank and type
- Turn number

### Extended Features

- Remaining live Suji
- Riichi declaration tile
- Turns since Riichi
- Opponent discard sequence
- Tedashi and Tsumogiri
- Dora and Dora proximity
- Opponent melds

### Experimental Configurations

| Model | Architecture        | Features             |
| ----- | ------------------- | -------------------- |
| B0    | Historical lookup   | Published categories |
| B1    | Logistic regression | Basic                |
| B2    | Logistic regression | Extended             |
| M1    | Neural network      | Basic                |
| M2    | Neural network      | Extended             |

Comparisons:

- B0 vs B1: Published statistics vs learned probabilities
- B1 vs M1: Effect of model architecture
- B2 vs M2: Effect of model architecture with more information
- B1 vs B2: Effect of additional features on LR
- M1 vs M2: Effect of additional features on NN

This separates improvements caused by additional
information from improvements caused by model architecture.

## 7. Statistical Reliability

Candidate samples from the same game are correlated.

Therefore:

- Split datasets by complete games.
- Repeat training with multiple random seeds.
- Report mean and standard deviation across runs.
- Calculate confidence intervals using game-level bootstrap.
- Compare models using the same test samples.

A small improvement in a metric does not necessarily
indicate a meaningful improvement.

## 8. Final Evaluation Table

| Model       | Brier | Log Loss | ROC-AUC | PR-AUC | Safe Rate | Latency |
| ----------- | ----- | -------- | ------- | ------ | --------- | ------- |
| Historical  | TBD   | TBD      | TBD     | TBD    | TBD       | TBD     |
| LR Basic    | TBD   | TBD      | TBD     | TBD    | TBD       | TBD     |
| LR Extended | TBD   | TBD      | TBD     | TBD    | TBD       | TBD     |
| NN Basic    | TBD   | TBD      | TBD     | TBD    | TBD       | TBD     |
| NN Extended | TBD   | TBD      | TBD     | TBD    | TBD       | TBD     |

Primary metrics:

1. Brier score
2. PR-AUC
3. Safe discard selection rate

Secondary metrics:

- Log loss
- ROC-AUC
- Probability calibration
- Inference latency

## 9. Research Questions

### RQ1: Statistical Baseline

Can a learned defensive model outperform published
historical Mahjong danger statistics?

### RQ2: Model Architecture

Can a neural network predict tile-specific deal-in risk
more accurately than logistic regression when both
models receive identical input features?

### RQ3: Feature Engineering

How much do additional Mahjong defensive features
improve prediction performance?

### RQ4: Dataset Size

How does the amount of historical training data affect
the relative performance of logistic regression and
neural networks?

### RQ5: Practical Defensive Performance

Can improved probability prediction reduce the frequency
of dangerous discard selections?

## 10. Limitations

- A single game situation cannot establish the true
  probability of a tile being dangerous.
- Probabilities must be evaluated across many observations.
- Historical statistics may not generalize to other
  player skill levels or Mahjong platforms.
- Published statistics may use different definitions
  of deal-in risk.
- Legal ron probability is not necessarily identical
  to actual observed deal-in probability.
- Immediate discard safety does not represent complete
  round-level expected value.
- Neural networks are not guaranteed to outperform
  simpler statistical models.

## 11. Expected Contribution

The defensive evaluator provides:

- Deterministic defensive evidence
- Estimated tile-specific deal-in probabilities
- Comparative evaluation of statistical and neural models
- Potential expected deal-in loss calculations
- Verified defensive information for the LLM commentator

The research objective is to determine whether neural
networks provide measurable improvements over traditional
Mahjong defensive methods, rather than assuming that
more complex models are inherently superior.
