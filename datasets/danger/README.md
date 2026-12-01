# Danger Model Documentation

Category: **Danger**

This is the category index for the completed danger-model work. Canonical
documents remain at their established paths one level above so existing links
and future-agent instructions do not break.

| Document | Purpose |
| --- | --- |
| [`feature_extraction_plan.md`](feature_extraction_plan.md) | Feature reconstruction, schema, labels, and leakage controls |
| [`training_plan.md`](training_plan.md) | Defensive architecture and separation of tenpai from danger |
| [`model_experiment_plan.md`](model_experiment_plan.md) | F1/F2C/F3C experiment design |
| [`metrics.md`](metrics.md) | Probability metrics and evaluation policy |
| [`model_metrics.md`](model_metrics.md) | Completed results and conclusions |
| [`implementation_progress.md`](implementation_progress.md) | Implementation and training history |
| [`../../mahjong-commentator/training/pipeline.md`](../../mahjong-commentator/training/pipeline.md) | Extraction/training call chain and commands |

The danger model estimates legal-Ron probability for each candidate tile
against an accepted-Riichi opponent. It does not estimate whether a non-Riichi
opponent is in tenpai. The latter is planned separately in
[`../tenpai/tenpai_model_plan.md`](../tenpai/tenpai_model_plan.md).
