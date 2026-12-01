# Defensive Model Architecture and Training Strategy

Category: **Danger architecture**. The Tenpai component is specified separately
in `../tenpai/tenpai_model_plan.md`.

## 1. Should Tenpai Probability and Tile Danger Be Separated?

There are two possible approaches to predicting tile-specific
deal-in risk.

### Approach A: Separate Prediction Models

Decompose the deal-in probability into two components:

$$
P(Ron \mid X,t)
=
P(Tenpai \mid X)
\times
P(Ron \mid Tenpai,X,t)
$$

Where:

- X: Observable game state
- t: Candidate discard tile
- P(Tenpai | X): Probability that the opponent is in tenpai
- P(Ron | Tenpai, X, t): Probability that the opponent can
  legally ron the candidate, given that they are in tenpai

This approach requires two separate prediction models.

#### Model A1: Tenpai Prediction

Input features:

- Turn number
- Number of open melds
- Riichi status
- Opponent discard sequence
- Tedashi and Tsumogiri
- Discarded Dora
- Recent calls

Output:

- Probability that the target opponent is in tenpai

Training label:

- 1: Opponent is in tenpai
- 0: Opponent is not in tenpai

For an opponent who has successfully declared Riichi,
the tenpai probability is deterministically 100% under
normal legal gameplay.

#### Model A2: Conditional Tile Danger Prediction

Input features:

- Candidate tile
- Suji
- Kabe
- One Chance
- Genbutsu
- Visible tile counts
- Turn number
- Opponent discard history
- Riichi status
- Open melds

Output:

- Probability that the opponent can legally ron the
  candidate tile, given that they are in tenpai

Training label:

- 1: Opponent can legally ron the candidate
- 0: Opponent cannot legally ron the candidate

Only situations where the opponent is actually in tenpai
should be included in the training dataset for this model.

Importantly, tenpai does not necessarily mean that the
opponent can legally ron. Furiten and yaku requirements
must still be considered.

### Example

Suppose an opponent has:

- Tenpai probability: 40%
- Conditional danger of 5m: 15%

The overall deal-in risk is:

$$
P(Ron) = 0.4 \times 0.15 = 0.06
$$

Therefore, the estimated deal-in risk is 6%.

If the same opponent has declared Riichi:

$$
P(Ron) = 1.0 \times 0.15 = 0.15
$$

The estimated deal-in risk becomes 15%, assuming the
same conditional danger estimate.

### Advantages

- More interpretable.
- Separates opponent readiness from tile-specific danger.
- Each model can be evaluated independently.
- Can directly reuse published conditional danger statistics.
- More suitable for LLM explanations.
- Allows deterministic Riichi tenpai probability overrides.

### Disadvantages

- Requires training and maintaining two models.
- Requires reliable tenpai ground-truth labels.
- Errors from both models can affect the final prediction.
- Both component models require sufficient calibration.

## 2. Approach B: Direct Deal-in Risk Prediction

Instead of separating the probabilities, train a single
model to directly predict:

$$
P(Ron \mid X,t)
$$

The training dataset includes opponents regardless of
whether they are in tenpai.

### Training Labels

- Opponent not in tenpai: 0
- Opponent in tenpai but cannot ron candidate: 0
- Opponent in tenpai and can legally ron candidate: 1

### Example Training Data

| Riichi | Actual Tenpai | Candidate | Suji | Label |
| ------ | ------------- | --------- | ---- | ----: |
| Yes    | Yes           | 5m        | No   |     1 |
| Yes    | Yes           | 2p        | Yes  |     0 |
| No     | Yes           | 7s        | No   |     1 |
| No     | No            | 5m        | No   |     0 |
| No     | No            | 3p        | Yes  |     0 |

Actual tenpai status is hidden information and must not
be included as a model input.

It is shown here only to explain label generation.

Observable Riichi status can be included as an input.

### Advantages

- Only one model is required.
- Simpler inference pipeline.
- Directly optimizes the final prediction target.
- Can learn interactions between tenpai likelihood
  and tile-specific danger.

### Disadvantages

- Less interpretable.
- More severe class imbalance.
- May learn to predict low danger simply because most
  opponents are not in tenpai.
- More difficult to distinguish errors in tenpai
  prediction from errors in tile danger prediction.

## 3. Comparison of Both Approaches

| Aspect                           | Separate Models                    | Direct Model        |
| -------------------------------- | ---------------------------------- | ------------------- |
| Number of models                 | 2                                  | 1                   |
| Interpretability                 | Higher                             | Lower               |
| Training complexity              | Higher                             | Lower               |
| Class imbalance                  | Less severe for conditional danger | More severe         |
| LLM explanation                  | Easier                             | More difficult      |
| Published statistics integration | Easier                             | Less direct         |
| Prediction performance           | Requires evaluation                | Requires evaluation |

Neither approach is guaranteed to outperform the other.

This could itself become a research experiment.

## 4. Should Tile Danger Be Trained Only Against Riichi?

For the initial implementation, yes.

Restricting the training dataset to Riichi opponents
provides a controlled environment where the opponent
is known to be in tenpai.

This simplifies the prediction problem to:

$$
P(Ron \mid Riichi,X,t)
$$

There is no need to estimate tenpai probability because:

$$
P(Tenpai \mid Riichi) = 1
$$

### Important Distinction

The following probabilities are not necessarily equal:

$$
P(Ron \mid Riichi,X,t)
$$

$$
P(Ron \mid Tenpai,X,t)
$$

Riichi, Damaten and open tenpai opponents may have
different waiting patterns, hand structures and
discard distributions.

Therefore, a model trained exclusively against Riichi
opponents should not automatically be applied to
all tenpai opponents.

For example:

- Riichi opponents may have more Ryanmen waits.
- Open opponents may have different yaku restrictions.
- Open melds provide additional observable information.
- Damaten opponents may have different strategic incentives.

These differences should be investigated empirically.

## 5. Recommended Training Stages

### Stage 1: Riichi-Only Tile Danger

Train and evaluate:

- Published historical statistical baseline
- Logistic regression
- Neural network

Only include successfully declared Riichi opponents.

Prediction target:

$$
P(Ron \mid Riichi,X,t)
$$

This should be the initial defensive prediction experiment.

### Stage 2: General Tenpai Prediction

Train a separate model to predict whether an opponent
without Riichi is in tenpai.

Prediction target:

$$
P(Tenpai \mid X)
$$

Training data should include both tenpai and non-tenpai
opponents.

### Stage 3: General Conditional Tile Danger

Extend the tile danger training dataset to include:

- Riichi tenpai
- Closed Damaten
- Open tenpai

Only include opponents who are actually in tenpai.

Include Riichi status and open meld information as
observable model features.

Prediction target:

$$
P(Ron \mid Tenpai,X,t)
$$

### Stage 4: Combined Defensive Model

Combine the tenpai prediction model and conditional
tile danger model.

$$
P(Ron \mid X,t)
=
P(Tenpai \mid X)
\times
P(Ron \mid Tenpai,X,t)
$$

For Riichi opponents, override the tenpai probability
to 1.0.

### Stage 5: Compare Against Direct Prediction

Train a direct deal-in prediction model using all
opponent states.

Compare:

- Separate tenpai and conditional danger models
- Direct deal-in probability model

Both approaches must be evaluated on the same
held-out opponent states and discard candidates.

## 6. Should Tile Danger Be Predicted Separately for Each Opponent?

Yes.

Defensive risk is inherently opponent-specific.

The same tile can be:

- Genbutsu against opponent A.
- Non-suji against opponent B.
- Suji against opponent C.

Therefore, each candidate discard must be evaluated
against each of the three opponents independently.

However, this does NOT mean training three separate
neural networks.

Train one shared model that accepts information about
a particular target opponent.

## 7. Shared Model Architecture

For each decision:

1. Generate all legal discard candidates.
2. Select a target opponent.
3. Extract opponent-specific defensive features.
4. Predict the risk against that opponent.
5. Repeat for the other opponents.

The same trained model is reused for every opponent.

Example:

$$
p_A = f(X_A,t)
$$

$$
p_B = f(X_B,t)
$$

$$
p_C = f(X_C,t)
$$

Where:

- f: Shared trained prediction model
- X_A: Observable features against opponent A
- X_B: Observable features against opponent B
- X_C: Observable features against opponent C
- t: Candidate discard tile

The model parameters remain identical.

Only the input features change.

## 8. Training Dataset Structure

Each training sample represents:

    One game
    One round
    One decision
    One candidate discard
    One target opponent

### Example

Suppose the acting player can discard 5m.

| Candidate | Target     | Riichi | Genbutsu | Suji | Label |
| --------- | ---------- | ------ | -------- | ---- | ----: |
| 5m        | Opponent A | Yes    | No       | None |     1 |
| 5m        | Opponent B | No     | Yes      | N/A  |     0 |
| 5m        | Opponent C | Yes    | No       | Full |     0 |

The same candidate produces three training samples.

If there are 10 unique legal discard candidates,
one decision can generate up to:

$$
10 \times 3 = 30
$$

candidate-opponent samples.

For the initial Riichi-only experiment, only generate
samples against Riichi opponents.

For example, if two opponents are in Riichi:

$$
10 \times 2 = 20
$$

training samples.

## 9. Opponent-Specific vs Shared Features

### Opponent-Specific Features

- Riichi status
- Genbutsu
- Suji
- Opponent discard sequence
- Remaining live Suji
- Riichi declaration tile
- Turns since Riichi
- Number of open melds
- Opponent meld composition
- Opponent seat wind
- Opponent dealer status
- Opponent position relative to the acting player

### Shared Game-State Features

- Candidate tile
- Kabe
- One Chance
- Visible tile counts
- Dora indicators
- Round wind
- Current turn
- Remaining wall size

Kabe and One Chance are primarily derived from shared
visible tile information.

However, their significance may interact with the
target opponent's discard history and melds.

The model should receive both shared and
opponent-specific features.

## 10. Combining Risks Against Multiple Opponents

Suppose the model predicts the following risks
for discarding 5m:

| Opponent | Tenpai Probability | Conditional Danger | Overall Risk |
| -------- | -----------------: | -----------------: | -----------: |
| A        |               100% |                12% |          12% |
| B        |                40% |                10% |           4% |
| C        |                20% |                 5% |           1% |

The individual probabilities are:

$$
p_A = 0.12
$$

$$
p_B = 0.04
$$

$$
p_C = 0.01
$$

### Method 1: Maximum Risk

$$
P_{max} = \max(p_A,p_B,p_C)
$$

Result:

$$
P_{max} = 12\%
$$

This identifies the most threatening opponent.

However, it does not represent the total probability
of dealing into any opponent.

### Method 2: Independence Approximation

Assuming opponent ron events are independent:

$$
P_{any}
=
1-\prod_{i=1}^{3}(1-p_i)
$$

For the example:

$$
P_{any}
=
1-(0.88)(0.96)(0.99)
$$

$$
P_{any} = 16.3648\%
$$

This estimates the probability that at least one
opponent can ron the discarded tile.

However, opponent hands are not statistically independent
because all players draw from the same set of tiles.

Therefore, this is an approximation rather than an
exact combined probability.

### Method 3: Probability Bounds

Without assuming independence:

$$
\max(p_A,p_B,p_C)
\leq P_{any}
\leq \min(1,p_A+p_B+p_C)
$$

For this example:

$$
12\% \leq P_{any} \leq 17\%
$$

### Method 4: Direct Multi-Opponent Prediction

Train an additional model to predict whether any
opponent can legally ron the candidate.

This would require information about all opponents
simultaneously.

This is a possible future extension but is not
necessary for the initial implementation.

## 11. Expected Deal-in Loss

Opponent-specific predictions are particularly useful
when calculating expected point loss.

For each opponent:

$$
EL_i(t)
=
P(Ron_i \mid X,t)
\times
E[Loss_i \mid Ron_i,X,t]
$$

### Example

| Opponent | Deal-in Risk | Average Ron Score | Expected Loss |
| -------- | -----------: | ----------------: | ------------: |
| A        |          12% |              8000 |           960 |
| B        |           4% |              3900 |           156 |
| C        |           1% |             12000 |           120 |

Under rules that allow all eligible opponents to ron,
the additive expected loss is:

$$
EL_{total}(t)
=
\sum_{i=1}^{3}EL_i(t)
$$

$$
EL_{total}(t)=960+156+120=1236
$$

Unlike the independence approximation, linearity of
expectation does not require independent events.

However, the calculation must account for the actual
multiple-ron rules and point-payment conditions.

This represents immediate expected deal-in loss,
not full round-level expected value.

## 12. Evaluation Metrics

### Tenpai Prediction Model

- Brier score
- Log loss
- ROC-AUC
- PR-AUC
- Probability calibration

### Conditional Tile Danger Model

- Brier score
- Log loss
- ROC-AUC
- PR-AUC
- Safe discard selection rate

Evaluate only against opponents who are actually
in tenpai.

### Combined Defensive Model

- Overall Brier score
- Overall log loss
- Probability calibration
- Safe discard selection rate
- Expected loss prediction error, if implemented

Evaluate against all eligible opponents, regardless
of their actual tenpai status.

The direct model and combined model must be evaluated
on identical test samples.

Do not directly compare a Riichi-only conditional
Brier score against an all-opponent Brier score,
because the underlying sample populations differ.

## 13. Proposed Research Experiments

### Experiment 1: Riichi-Only Defensive Prediction

Compare:

- Published historical statistics
- Logistic regression
- Neural network

Objective:

Determine whether learned models improve conditional
tile danger prediction against Riichi opponents.

### Experiment 2: Tenpai Prediction

Compare:

- Published historical tenpai statistics
- Logistic regression
- Neural network

Objective:

Determine whether learned models improve opponent
tenpai probability estimation.

### Experiment 3: Factorized vs Direct Prediction

Compare:

| Model | Approach                          |
| ----- | --------------------------------- |
| F1    | Tenpai LR × Conditional Danger LR |
| F2    | Tenpai NN × Conditional Danger NN |
| D1    | Direct Logistic Regression        |
| D2    | Direct Neural Network             |

Objective:

Determine whether explicitly separating tenpai
probability from tile danger improves prediction.

Use equivalent observable information, the same
source games and identical held-out test samples.

## 14. Recommended FYP Architecture

    Observable Game State
             |
             v
    Defensive Feature Extractor
             |
             v
    Candidate-Opponent Feature Vector
             |
       +-----+-----+
       |           |
       v           v
    Tenpai      Conditional
    Model       Danger Model
       |           |
       v           v
    P(Tenpai)   P(Ron | Tenpai)
       |           |
       +-----+-----+
             |
             v
    Opponent-Specific Deal-in Risk
             |
             v
    Expected Deal-in Loss
             |
             v
    Offensive / Defensive Comparison
             |
             v
    LLM Interactive Explanation

## 15. Final Recommendation

For the current FYP implementation:

1. Complete deterministic defensive feature extraction.
2. Restrict training to Riichi opponents initially.
3. Train one shared opponent-specific tile danger model.
4. Compare historical statistics, logistic regression
   and neural networks.
5. Evaluate all models on identical unseen games.
6. Extend to non-Riichi tenpai prediction afterward.
7. Train a general conditional danger model.
8. Compare separate prediction against direct prediction.
9. Introduce expected deal-in loss estimation.

The initial model should predict:

$$
P(Ron \mid Riichi,X,t)
$$

The eventual general model should predict:

$$
P(Ron \mid X,t)
=
P(Tenpai \mid X)
\times
P(Ron \mid Tenpai,X,t)
$$

Use one shared model for all opponents, rather than
training a separate model for each opponent.

This provides a manageable initial implementation
while preserving a clear path toward a more complete
Mahjong defensive prediction system.

The proposed architecture is a research design, not
an experimentally validated conclusion. Whether the
factorized approach outperforms direct prediction
must be determined through controlled experiments.

======================

# Training Data Sampling Strategy

## 1. Should Training Games Be Selected Randomly?

Yes, but random sampling should be performed at the
game level rather than the individual discard level.

For example, suppose the Houou dataset contains
2 million games.

We can randomly select:

- 10,000 games for training
- 2,000 games for validation
- 2,000 games for testing

Use a fixed random seed to ensure reproducibility.

Alternatively, use a chronological split:

| Dataset    | Period    |
| ---------- | --------- |
| Training   | 2021–2023 |
| Validation | 2024      |
| Testing    | 2025      |

A chronological split is preferable for evaluating
generalization to future games and avoiding overlap
with older published historical statistics.

Games can still be randomly sampled within each period.

## 2. Should Consecutive Turns Be Included?

Yes. Every eligible discard decision after Riichi
should initially be included.

For example:

| Turns Since Riichi | Candidate | Suji | Genbutsu | Label |
| -----------------: | --------- | ---- | -------- | ----: |
|                  1 | 5m        | None | No       |     1 |
|                  2 | 5m        | None | No       |     1 |
|                  3 | 5m        | Half | No       |     1 |
|                  4 | 5m        | Half | No       |     1 |

Although the opponent's concealed hand may remain
unchanged after Riichi, the observable information
available to the acting player changes.

For example:

- More tiles become visible.
- More Suji become available.
- New Kabe may appear.
- New Genbutsu may become available.
- Remaining wall size decreases.
- The acting player's hand changes.

The model needs to learn how these changes affect
estimated danger.

## 3. Example of Consecutive Turns

Suppose opponent A declares Riichi with a 2m–5m wait.

The acting player does not know the opponent's wait.

### Turn 1 After Riichi

- Candidate: 5m
- Visible 3m: 1
- Visible 4m: 1
- Suji: None
- Ground truth: 1

### Turn 2 After Riichi

- Candidate: 5m
- Visible 3m: 2
- Visible 4m: 1
- Suji: None
- Ground truth: 1

### Turn 3 After Riichi

- Candidate: 5m
- Visible 3m: 2
- Visible 4m: 2
- Suji: Half
- Ground truth: 1

All three observations are valid training samples.

The ground truth remains unchanged, but the observable
evidence changes.

The model learns the relationship between observable
evidence and actual danger across many different games.

## 4. Problem: Correlated Training Samples

Consecutive turns are not independent observations.

For example, if one opponent waits for 5m throughout
eight consecutive turns, the dataset may contain
eight similar positive samples.

This creates several potential problems:

- Long rounds contribute more training samples.
- Certain waiting patterns may be overrepresented.
- Consecutive samples contain redundant information.
- Dataset size may exaggerate the amount of independent
  information available.

However, correlated samples are not inherently invalid
for training a neural network.

The most important requirement is preventing
information leakage during evaluation.

## 5. Avoiding Data Leakage

### Incorrect Approach

Randomly split individual discard samples.

| Game   | Turn | Dataset    |
| ------ | ---: | ---------- |
| Game A |    5 | Training   |
| Game A |    6 | Testing    |
| Game A |    7 | Training   |
| Game A |    8 | Validation |

The model may encounter nearly identical game states
during training and testing.

This can artificially inflate evaluation performance.

### Correct Approach

Split complete games before generating training samples.

| Game   | Turns | Dataset    |
| ------ | ----- | ---------- |
| Game A | All   | Training   |
| Game B | All   | Training   |
| Game C | All   | Validation |
| Game D | All   | Testing    |

Every round, turn, candidate and opponent belonging
to the same game must remain in the same dataset.

Duplicate games must also be removed before splitting.

## 6. Should Every Candidate Discard Be Included?

Yes.

Do not only include the tile that the expert player
actually discarded.

Suppose the acting player's legal discard candidates
are:

    1m, 2m, 5m, 7p, 9s

The expert actually discards 9s.

The opponent's actual wait is 2m and 5m.

Generate the following samples:

| Candidate | Actually Discarded | Label |
| --------- | ------------------ | ----: |
| 1m        | No                 |     0 |
| 2m        | No                 |     1 |
| 5m        | No                 |     1 |
| 7p        | No                 |     0 |
| 9s        | Yes                |     0 |

Otherwise, the dataset may contain very few dangerous
tiles because expert players actively avoid them.

This creates selection bias.

The model should learn whether a tile is dangerous,
rather than whether an expert chooses to discard it.

Only generate candidates that are legal under the
current game state, including Riichi and Kuikae
restrictions where applicable.

## 7. Sampling Strategies

### Strategy A: Include Every Eligible Decision

Include all eligible turns, candidates and opponents.

Advantages:

- Maximum use of available information.
- Preserves naturally occurring decision frequencies.
- Learns defensive changes throughout the round.

Disadvantages:

- Large dataset.
- Correlated observations.
- Greater contribution from longer rounds.

Recommended for the initial implementation.

### Strategy B: Sample Every N Turns

For example, only include every second eligible
decision after Riichi.

Advantages:

- Reduces dataset size.
- Reduces temporal redundancy.
- Faster preprocessing and training.

Disadvantages:

- Loses some observable game-state changes.
- May introduce sampling bias depending on the
  sampling interval.

### Strategy C: Randomly Sample Decisions Per Riichi

For each Riichi declaration, randomly select a maximum
of K subsequent eligible decisions.

For example:

    Maximum decisions per Riichi = 5

Advantages:

- Reduces the dominance of long rounds.
- Reduces redundant samples.
- Controls dataset size.

Disadvantages:

- Discards potentially useful information.
- Changes the distribution of training observations.

## 8. Should Training Samples Be Shuffled?

Yes.

There are two different operations:

1. Randomly selecting complete games.
2. Shuffling extracted training samples.

For a standard MLP or logistic regression, consecutive
turns do not need to be presented in chronological order.

Each sample contains the observable features of its
current game state.

For example:

    Game A, Turn 5, Candidate 5m
    Game C, Turn 12, Candidate 7p
    Game B, Turn 8, Candidate 2s
    Game A, Turn 6, Candidate 5m

Shuffling training samples helps prevent consecutive,
highly similar observations from dominating individual
training batches.

However, if a future model uses an LSTM or Transformer
to process discard sequences, chronological order
within each input sequence must be preserved.

## 9. Preventing Future Information Leakage

Features must be extracted using only information
available immediately before the candidate discard.

For example, when evaluating Turn 5:

Allowed:

- Own current hand
- Discards from previous turns
- Current visible tile counts
- Current Riichi status
- Currently revealed Dora indicators

Not allowed:

- Discards from Turn 6 onwards
- Future Dora indicators
- Final round outcome
- Opponent concealed hands
- Actual opponent waits as input features

Opponent concealed hands are used exclusively for
ground-truth generation.

Furiten must also be reconstructed according to the
game state at the current decision.

## 10. Recommended Dataset Generation Pipeline

    Houou MJAI Dataset
            |
            v
    Remove Duplicate Games
            |
            v
    Split Complete Games
            |
      +-----+-----+
      |     |     |
    Train  Val   Test
      |     |     |
      v     v     v
    Replay Each Game Chronologically
            |
            v
    Identify Eligible Discard Decisions
            |
            v
    Generate All Legal Discard Candidates
            |
            v
    Identify Riichi Opponents
            |
            v
    Extract Observable Defensive Features
            |
            v
    Generate Ground Truth Using Hidden Hands
            |
            v
    Save Candidate-Opponent Samples
            |
            v
    Shuffle Training Samples
            |
            v
    Train LR / Neural Network

## 11. Potential Research Experiment

Investigate whether consecutive training samples
provide useful additional information or mainly
introduce redundancy.

| Experiment | Sampling Strategy              |
| ---------- | ------------------------------ |
| E1         | Every eligible decision        |
| E2         | Every second eligible decision |
| E3         | Maximum 5 decisions per Riichi |
| E4         | One random decision per Riichi |

Compare:

- Brier score
- PR-AUC
- Safe discard selection rate
- Training time
- Dataset size

All experiments should use the same training games
and identical held-out test samples.

An additional comparison using equal training sample
counts can help separate the effect of sampling
strategy from the effect of dataset size.

## 12. Final Recommendation

For the initial FYP implementation:

- Randomly sample complete Houou games.
- Split games before extracting individual samples.
- Include every eligible decision after Riichi.
- Include consecutive turns.
- Include all legal discard candidates.
- Generate separate samples for each Riichi opponent.
- Shuffle training samples before model training.
- Keep validation and testing datasets fixed.
- Calculate confidence intervals at the game level.

Do not introduce complicated sampling strategies
until the initial training pipeline is working.

Consecutive turns are valid training observations,
even if their ground-truth labels remain unchanged.

The important distinction is:

    Correlated training samples are acceptable.
    Correlated samples leaking across training and
    testing datasets are not.

Whether subsampling improves generalization or
computational efficiency should be determined
experimentally rather than assumed.

# Training Data Sampling Strategy

## 1. Should Training Games Be Selected Randomly?

Yes, but random sampling should be performed at the
game level rather than the individual discard level.

For example, suppose the Houou dataset contains
2 million games.

We can randomly select:

- 10,000 games for training
- 2,000 games for validation
- 2,000 games for testing

Use a fixed random seed to ensure reproducibility.

Alternatively, use a chronological split:

| Dataset    | Period    |
| ---------- | --------- |
| Training   | 2021–2023 |
| Validation | 2024      |
| Testing    | 2025      |

A chronological split is preferable for evaluating
generalization to future games and avoiding overlap
with older published historical statistics.

Games can still be randomly sampled within each period.

## 2. Should Consecutive Turns Be Included?

Yes. Every eligible discard decision after Riichi
should initially be included.

For example:

| Turns Since Riichi | Candidate | Suji | Genbutsu | Label |
| -----------------: | --------- | ---- | -------- | ----: |
|                  1 | 5m        | None | No       |     1 |
|                  2 | 5m        | None | No       |     1 |
|                  3 | 5m        | Half | No       |     1 |
|                  4 | 5m        | Half | No       |     1 |

Although the opponent's concealed hand may remain
unchanged after Riichi, the observable information
available to the acting player changes.

For example:

- More tiles become visible.
- More Suji become available.
- New Kabe may appear.
- New Genbutsu may become available.
- Remaining wall size decreases.
- The acting player's hand changes.

The model needs to learn how these changes affect
estimated danger.

## 3. Example of Consecutive Turns

Suppose opponent A declares Riichi with a 2m–5m wait.

The acting player does not know the opponent's wait.

### Turn 1 After Riichi

- Candidate: 5m
- Visible 3m: 1
- Visible 4m: 1
- Suji: None
- Ground truth: 1

### Turn 2 After Riichi

- Candidate: 5m
- Visible 3m: 2
- Visible 4m: 1
- Suji: None
- Ground truth: 1

### Turn 3 After Riichi

- Candidate: 5m
- Visible 3m: 2
- Visible 4m: 2
- Suji: Half
- Ground truth: 1

All three observations are valid training samples.

The ground truth remains unchanged, but the observable
evidence changes.

The model learns the relationship between observable
evidence and actual danger across many different games.

## 4. Problem: Correlated Training Samples

Consecutive turns are not independent observations.

For example, if one opponent waits for 5m throughout
eight consecutive turns, the dataset may contain
eight similar positive samples.

This creates several potential problems:

- Long rounds contribute more training samples.
- Certain waiting patterns may be overrepresented.
- Consecutive samples contain redundant information.
- Dataset size may exaggerate the amount of independent
  information available.

However, correlated samples are not inherently invalid
for training a neural network.

The most important requirement is preventing
information leakage during evaluation.

## 5. Avoiding Data Leakage

### Incorrect Approach

Randomly split individual discard samples.

| Game   | Turn | Dataset    |
| ------ | ---: | ---------- |
| Game A |    5 | Training   |
| Game A |    6 | Testing    |
| Game A |    7 | Training   |
| Game A |    8 | Validation |

The model may encounter nearly identical game states
during training and testing.

This can artificially inflate evaluation performance.

### Correct Approach

Split complete games before generating training samples.

| Game   | Turns | Dataset    |
| ------ | ----- | ---------- |
| Game A | All   | Training   |
| Game B | All   | Training   |
| Game C | All   | Validation |
| Game D | All   | Testing    |

Every round, turn, candidate and opponent belonging
to the same game must remain in the same dataset.

Duplicate games must also be removed before splitting.

## 6. Should Every Candidate Discard Be Included?

Yes.

Do not only include the tile that the expert player
actually discarded.

Suppose the acting player's legal discard candidates
are:

    1m, 2m, 5m, 7p, 9s

The expert actually discards 9s.

The opponent's actual wait is 2m and 5m.

Generate the following samples:

| Candidate | Actually Discarded | Label |
| --------- | ------------------ | ----: |
| 1m        | No                 |     0 |
| 2m        | No                 |     1 |
| 5m        | No                 |     1 |
| 7p        | No                 |     0 |
| 9s        | Yes                |     0 |

Otherwise, the dataset may contain very few dangerous
tiles because expert players actively avoid them.

This creates selection bias.

The model should learn whether a tile is dangerous,
rather than whether an expert chooses to discard it.

Only generate candidates that are legal under the
current game state, including Riichi and Kuikae
restrictions where applicable.

## 7. Sampling Strategies

### Strategy A: Include Every Eligible Decision

Include all eligible turns, candidates and opponents.

Advantages:

- Maximum use of available information.
- Preserves naturally occurring decision frequencies.
- Learns defensive changes throughout the round.

Disadvantages:

- Large dataset.
- Correlated observations.
- Greater contribution from longer rounds.

Recommended for the initial implementation.

### Strategy B: Sample Every N Turns

For example, only include every second eligible
decision after Riichi.

Advantages:

- Reduces dataset size.
- Reduces temporal redundancy.
- Faster preprocessing and training.

Disadvantages:

- Loses some observable game-state changes.
- May introduce sampling bias depending on the
  sampling interval.

### Strategy C: Randomly Sample Decisions Per Riichi

For each Riichi declaration, randomly select a maximum
of K subsequent eligible decisions.

For example:

    Maximum decisions per Riichi = 5

Advantages:

- Reduces the dominance of long rounds.
- Reduces redundant samples.
- Controls dataset size.

Disadvantages:

- Discards potentially useful information.
- Changes the distribution of training observations.

## 8. Should Training Samples Be Shuffled?

Yes.

There are two different operations:

1. Randomly selecting complete games.
2. Shuffling extracted training samples.

For a standard MLP or logistic regression, consecutive
turns do not need to be presented in chronological order.

Each sample contains the observable features of its
current game state.

For example:

    Game A, Turn 5, Candidate 5m
    Game C, Turn 12, Candidate 7p
    Game B, Turn 8, Candidate 2s
    Game A, Turn 6, Candidate 5m

Shuffling training samples helps prevent consecutive,
highly similar observations from dominating individual
training batches.

However, if a future model uses an LSTM or Transformer
to process discard sequences, chronological order
within each input sequence must be preserved.

## 9. Preventing Future Information Leakage

Features must be extracted using only information
available immediately before the candidate discard.

For example, when evaluating Turn 5:

Allowed:

- Own current hand
- Discards from previous turns
- Current visible tile counts
- Current Riichi status
- Currently revealed Dora indicators

Not allowed:

- Discards from Turn 6 onwards
- Future Dora indicators
- Final round outcome
- Opponent concealed hands
- Actual opponent waits as input features

Opponent concealed hands are used exclusively for
ground-truth generation.

Furiten must also be reconstructed according to the
game state at the current decision.

## 10. Recommended Dataset Generation Pipeline

    Houou MJAI Dataset
            |
            v
    Remove Duplicate Games
            |
            v
    Split Complete Games
            |
      +-----+-----+
      |     |     |
    Train  Val   Test
      |     |     |
      v     v     v
    Replay Each Game Chronologically
            |
            v
    Identify Eligible Discard Decisions
            |
            v
    Generate All Legal Discard Candidates
            |
            v
    Identify Riichi Opponents
            |
            v
    Extract Observable Defensive Features
            |
            v
    Generate Ground Truth Using Hidden Hands
            |
            v
    Save Candidate-Opponent Samples
            |
            v
    Shuffle Training Samples
            |
            v
    Train LR / Neural Network

## 11. Potential Research Experiment

Investigate whether consecutive training samples
provide useful additional information or mainly
introduce redundancy.

| Experiment | Sampling Strategy              |
| ---------- | ------------------------------ |
| E1         | Every eligible decision        |
| E2         | Every second eligible decision |
| E3         | Maximum 5 decisions per Riichi |
| E4         | One random decision per Riichi |

Compare:

- Brier score
- PR-AUC
- Safe discard selection rate
- Training time
- Dataset size

All experiments should use the same training games
and identical held-out test samples.

An additional comparison using equal training sample
counts can help separate the effect of sampling
strategy from the effect of dataset size.

## 12. Final Recommendation

For the initial FYP implementation:

- Randomly sample complete Houou games.
- Split games before extracting individual samples.
- Include every eligible decision after Riichi.
- Include consecutive turns.
- Include all legal discard candidates.
- Generate separate samples for each Riichi opponent.
- Shuffle training samples before model training.
- Keep validation and testing datasets fixed.
- Calculate confidence intervals at the game level.

Do not introduce complicated sampling strategies
until the initial training pipeline is working.

Consecutive turns are valid training observations,
even if their ground-truth labels remain unchanged.

The important distinction is:

    Correlated training samples are acceptable.
    Correlated samples leaking across training and
    testing datasets are not.

Whether subsampling improves generalization or
computational efficiency should be determined
experimentally rather than assumed.
