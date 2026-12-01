import unittest

import numpy as np
import pyarrow as pa
import torch

from training.modeling.data import Standardizer, encode_batch, feature_names
from training.modeling.evaluate import (
    evaluation_subsets, fit_temperature, metrics, safe_selection_rate, sigmoid,
)
from training.train_f1 import BlockShuffleBatchSampler
from training.train_tree_models import grid as tree_grid


class ModelingTests(unittest.TestCase):
    def test_block_sampler_covers_each_row_once(self):
        sampler = BlockShuffleBatchSampler(
            23, 4, torch.Generator().manual_seed(17), block_batches=2)
        values = [value for batch in sampler for value in batch]
        self.assertEqual(sorted(values), list(range(23)))
        self.assertEqual(len(values), len(set(values)))

    def test_f1v2_encoding_has_fixed_width_and_no_audit_inputs(self):
        row = {
            "row_id": "r", "decision_id": "d", "candidate_rank": 5,
            "candidate_suit": "m",
            "candidate_is_terminal": False, "candidate_is_honor": False,
            "candidate_is_yakuhai": False, "turn_number": 7,
            "round_wind": "E", "riichi_opponent_count": 1,
            "visible_counts": [0] * 34, "dora_tile_counts": [0] * 34,
            "candidate_visible_count": 2, "candidate_dora_count": 0,
            "candidate_dora_proximity_1": False,
            "candidate_dora_proximity_2": True,
            "target_is_dealer": False, "genbutsu": True,
            "suji_status": "partial", "suji_lower_safe": True,
            "suji_upper_safe": None, "suji_eliminated_ryanmen_count": 1,
            "suji_line_safe": [False] * 18,
            "remaining_live_suji_count": 17,
            "kabe_eliminated_pattern_count": 0,
            "one_chance_affected_pattern_count": 1,
            "label_can_ron_candidate": 0,
        }
        x, y, row_ids, decision_ids = encode_batch(pa.RecordBatch.from_pylist([row]))
        self.assertEqual(x.shape, (1, len(feature_names())))
        self.assertEqual(len(feature_names()), 128)
        self.assertEqual(y.tolist(), [0.0])
        self.assertEqual(row_ids.tolist(), ["r"])
        self.assertEqual(decision_ids.tolist(), ["d"])
        self.assertFalse(any("actual_discard" in name for name in feature_names()))

    def test_standardizer_does_not_change_binary_one_hot(self):
        x = np.vstack([np.zeros(128), np.ones(128)]).astype(np.float32)
        transformed = Standardizer.fit(x).transform(x)
        self.assertEqual(transformed[1, 0], 1.0)
        self.assertEqual(transformed[0, 0], 0.0)
        self.assertEqual(transformed[1, 21], 1.0)
        self.assertEqual(transformed[0, 21], -1.0)

    def test_f2c_feature_layout_is_compact_and_unique(self):
        names = feature_names("F2C")
        self.assertEqual(len(names), 241)
        self.assertEqual(len(set(names)), 241)
        self.assertEqual(names[:128], feature_names("F1"))
        self.assertEqual(
            sum(name.startswith("target_riichi_declaration_tile=") for name in names),
            34,
        )

    def test_f3c_feature_layout_is_cumulative_and_unique(self):
        names = feature_names("F3C")
        self.assertEqual(len(names), 271)
        self.assertEqual(len(set(names)), 271)
        self.assertEqual(names[:241], feature_names("F2C"))
        self.assertEqual(
            sum(name.startswith("actor_placement=") for name in names), 4)
        self.assertEqual(
            sum(name.startswith("target_placement=") for name in names), 4)
        self.assertEqual(sum(name.startswith("kyoku=") for name in names), 4)
        self.assertNotIn("all_last", names)

    def test_tree_model_grids_are_fixed_and_bounded(self):
        self.assertEqual(len(tree_grid("xgboost")), 4)
        self.assertEqual(len(tree_grid("catboost")), 4)
        forest = tree_grid("random_forest")
        self.assertEqual(len(forest), 4)
        self.assertEqual({item["max_depth"] for item in forest}, {12, 20})

    def test_metrics_and_temperature_are_finite(self):
        labels = np.asarray([0, 0, 1, 1], dtype=np.float32)
        logits = np.asarray([-2, -1, 1, 2], dtype=np.float32)
        temperature = fit_temperature(logits, labels)
        result = metrics(labels, sigmoid(logits / temperature))
        self.assertGreater(temperature, 0)
        self.assertLess(result["brier"], 0.25)
        self.assertGreater(result["roc_auc"], 0.5)

    def test_safe_selection_groups_decisions(self):
        result = safe_selection_rate(
            np.asarray([1, 0, 0, 1]), np.asarray([0.8, 0.2, 0.1, 0.3]),
            np.asarray(["a", "a", "b", "b"]),
        )
        self.assertEqual(result["decisions"], 2)
        self.assertEqual(result["dangerous_selections"], 0)

    def test_evaluation_subsets_and_genbutsu_override(self):
        result = evaluation_subsets(
            np.asarray([0, 1, 0, 1, 0, 0]),
            np.asarray([0.9, 0.2, 0.1, 0.3, 0.4, 0.2]),
            np.asarray(["a", "a", "b", "b", "c", "c"]),
            np.asarray([1, 0, 0, 0, 1, 0]),
        )
        self.assertIn("non_genbutsu_candidates", result)
        self.assertIn("decisions_without_genbutsu", result)
        self.assertEqual(
            result["safe_selection_genbutsu_override"]["dangerous_selections"], 0)


if __name__ == "__main__":
    unittest.main()
