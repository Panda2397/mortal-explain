import json
import tempfile
import unittest
from pathlib import Path

import pyarrow.dataset as ds

from evaluator.defend import extract_defense_evidence
from training.feature_extraction.features import build_f1_row
from training.feature_extraction.pipeline import extract_f1_dataset
from training.feature_extraction.split import build_manifest
from training.feature_extraction.state import FullInformationReplay


def start_event(score_offset=0):
    return {
        "type": "start_kyoku",
        "bakaze": "E",
        "kyoku": 1,
        "honba": 0,
        "kyotaku": 0,
        "oya": 1,
        "dora_marker": "8s",
        "scores": [25000 + score_offset, 25000, 25000, 25000 - score_offset],
        "tehais": [
            ["3m", "6m", "7m", "8m", "9m", "4p", "5p", "6p",
             "7p", "8p", "4s", "5s", "6s"],
            ["1m", "2m", "3m", "1p", "2p", "3p", "1s", "2s",
             "3s", "4m", "5m", "E", "E"],
            ["7m", "8m", "9m", "7p", "8p", "9p", "7s", "8s",
             "9s", "W", "W", "N", "N"],
            ["2m", "2m", "3m", "3m", "4m", "5m", "6m", "2p",
             "2p", "5p", "5p", "C", "C"],
        ],
    }


def game_events(score_offset=0):
    return [
        start_event(score_offset),
        {"type": "tsumo", "actor": 1, "pai": "9p"},
        {"type": "reach", "actor": 1},
        {"type": "dahai", "actor": 1, "pai": "9p", "tsumogiri": True},
        {"type": "reach_accepted", "actor": 1},
        {"type": "tsumo", "actor": 0, "pai": "P"},
        {"type": "dahai", "actor": 0, "pai": "7m", "tsumogiri": False},
        {"type": "tsumo", "actor": 2, "pai": "6m"},
        {"type": "dahai", "actor": 2, "pai": "6m", "tsumogiri": True},
        {"type": "tsumo", "actor": 0, "pai": "F"},
        {"type": "dahai", "actor": 0, "pai": "9m", "tsumogiri": False},
        {"type": "ryukyoku"},
    ]


def write_game(path, events):
    path.write_text(
        "".join(json.dumps(event) + "\n" for event in events),
        encoding="utf-8",
    )


class SharedEvidenceTests(unittest.TestCase):
    def test_shared_evidence_has_no_heuristic_probability(self):
        decision = {
            "player": 0,
            "hand": ["4m"],
            "visible_tiles": [],
            "discards_by_player": {0: [], 1: ["1m"], 2: [], 3: []},
            "riichi_by_player": {},
            "post_riichi_safe_tiles": {},
            "turn": 1,
            "meld_count_by_player": {},
            "dora_indicators": [],
        }
        value = extract_defense_evidence(decision, "4m")
        target = next(item for item in value["opponents"] if item["player_id"] == 1)
        self.assertNotIn("risk_estimate", target)
        self.assertEqual(len(target["suji"]["lines"]), 18)
        self.assertEqual(target["suji"]["remaining_live_count"], 17)


class ReplayAndLabelTests(unittest.TestCase):
    def decisions(self):
        replay = FullInformationReplay()
        values = []
        for event in game_events():
            decision = replay.apply(event)
            if decision and decision["targets"]:
                values.append((replay, decision))
        return values

    def test_consecutive_decisions_and_riichi_furiten(self):
        values = self.decisions()
        actor_zero = [item for item in values if item[1]["actor"] == 0]
        self.assertEqual(len(actor_zero), 2)

        replay, first = actor_zero[0]
        dangerous = build_f1_row(
            replay=replay,
            decision=first,
            game_id="g",
            game_hash="h",
            split="train",
            candidate="3m",
            target=1,
        )
        # The snapshot is privileged and immutable even though replay has moved.
        self.assertEqual(dangerous["label_can_ron_candidate"], 1)
        self.assertEqual(dangerous["label_structural_waits"], ["3m", "6m"])
        self.assertEqual(len(dangerous["suji_line_safe"]), 18)

        replay, second = actor_zero[1]
        after_pass = build_f1_row(
            replay=replay,
            decision=second,
            game_id="g",
            game_hash="h",
            split="train",
            candidate="3m",
            target=1,
        )
        self.assertTrue(after_pass["label_riichi_furiten"])
        self.assertEqual(after_pass["label_can_ron_candidate"], 0)

    def test_future_event_does_not_change_earlier_privileged_snapshot(self):
        replay = FullInformationReplay()
        first = None
        for event in game_events():
            decision = replay.apply(event)
            if decision and decision["actor"] == 0 and first is None:
                first = decision
        self.assertIsNotNone(first)
        self.assertFalse(first["privileged"][1]["riichi_furiten"])
        self.assertEqual(first["privileged"][1]["waits"], {"3m", "6m"})

    def test_actual_discard_is_positive_even_without_hora_event(self):
        replay = FullInformationReplay()
        dangerous_decision = None
        for event in game_events():
            decision = replay.apply(event)
            if decision and decision["actor"] == 2:
                dangerous_decision = decision
        self.assertIsNotNone(dangerous_decision)
        row = build_f1_row(
            replay=replay,
            decision=dangerous_decision,
            game_id="g",
            game_hash="h",
            split="train",
            candidate="6m",
            target=1,
        )
        self.assertTrue(row["candidate_was_actual"])
        self.assertEqual(row["label_can_ron_candidate"], 1)

    def test_permanent_furiten_zeros_all_ron_labels(self):
        replay = FullInformationReplay()
        first = None
        for event in game_events()[:7]:
            decision = replay.apply(event)
            if decision and decision["actor"] == 0:
                first = decision
        self.assertIsNotNone(first)
        first["privileged"][1]["permanent_furiten"] = True
        row = build_f1_row(
            replay=replay,
            decision=first,
            game_id="g",
            game_hash="h",
            split="train",
            candidate="3m",
            target=1,
        )
        self.assertTrue(row["label_candidate_is_structural_wait"])
        self.assertEqual(row["label_can_ron_candidate"], 0)


class SplitAndPipelineTests(unittest.TestCase):
    def test_f1v2_contains_only_approved_model_columns(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            output = root / "f1v2"
            raw.mkdir()
            write_game(raw / "game.jsonl", game_events())

            summary = extract_f1_dataset(
                raw,
                output,
                seed=17,
                batch_rows=20,
                progress_every_games=0,
                feature_set="F1v2",
            )
            self.assertEqual(summary["schema_version"], "f1v2-2.1.0")
            self.assertTrue(summary["model_ready"])
            split = next(name for name in ("train", "validation", "test")
                         if (output / name).exists())
            table = ds.dataset(output / split, format="parquet").to_table()
            self.assertEqual(table.num_columns, 29)
            self.assertNotIn("candidate", table.column_names)
            self.assertNotIn("actual_discard", table.column_names)
            self.assertNotIn("candidate_was_actual", table.column_names)
            self.assertNotIn("actor_hand_counts", table.column_names)
            self.assertNotIn("label_structural_waits", table.column_names)
            self.assertIn("candidate_rank", table.column_names)
            self.assertIn("label_can_ron_candidate", table.column_names)

    def test_f2_adds_only_audited_behavioral_delta(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            output = root / "f2"
            raw.mkdir()
            write_game(raw / "game.jsonl", game_events())

            summary = extract_f1_dataset(
                raw, output, seed=17, batch_rows=20,
                progress_every_games=0, feature_set="F2",
            )
            self.assertEqual(summary["schema_version"], "f2-3.0.0")
            split = next(name for name in ("train", "validation", "test")
                         if (output / name).exists())
            table = ds.dataset(output / split, format="parquet").to_table()
            self.assertEqual(table.num_columns, 35)
            self.assertNotIn("actual_discard", table.column_names)
            self.assertNotIn("riichi_accepted", table.column_names)
            self.assertNotIn("open_meld_count", table.column_names)
            self.assertEqual(set(table.column("target_discard_count").to_pylist()), {1})
            self.assertEqual(
                set(table.column("target_discards_since_riichi").to_pylist()), {0}
            )
            for values in table.column("target_discard_present").to_pylist():
                self.assertEqual(len(values), 20)
                self.assertEqual(values[0], True)
                self.assertFalse(any(values[1:]))
            for values in table.column("target_discard_is_riichi").to_pylist():
                self.assertEqual(sum(values), 1)

    def test_f2c_adds_compact_behavior_without_ordered_slots(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            output = root / "f2c"
            raw.mkdir()
            write_game(raw / "game.jsonl", game_events())

            summary = extract_f1_dataset(
                raw, output, seed=17, batch_rows=20,
                progress_every_games=0, feature_set="F2C",
            )
            self.assertEqual(summary["schema_version"], "f2c-3.1.0")
            split = next(name for name in ("train", "validation", "test")
                         if (output / name).exists())
            table = ds.dataset(output / split, format="parquet").to_table()
            self.assertEqual(table.num_columns, 40)
            self.assertNotIn("target_discard_tile_indices", table.column_names)
            self.assertNotIn("actual_discard", table.column_names)
            self.assertEqual(set(table.column("target_discard_count").to_pylist()), {1})
            self.assertEqual(
                set(table.column("target_pre_riichi_discard_count").to_pylist()), {0}
            )
            for tedashi, tsumogiri, suits in zip(
                table.column("target_tedashi_counts").to_pylist(),
                table.column("target_tsumogiri_counts").to_pylist(),
                table.column("target_recent_suit_counts").to_pylist(),
            ):
                self.assertEqual(len(tedashi), 34)
                self.assertEqual(len(tsumogiri), 34)
                self.assertEqual(sum(tedashi), 0)
                self.assertEqual(sum(tsumogiri), 1)
                self.assertEqual(sum(suits), 1)

    def test_f3c_adds_decision_time_strategic_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            output = root / "f3c"
            raw.mkdir()
            write_game(raw / "game.jsonl", game_events())

            summary = extract_f1_dataset(
                raw, output, seed=17, batch_rows=20,
                progress_every_games=0, feature_set="F3C",
            )
            self.assertEqual(summary["schema_version"], "f3c-4.0.0")
            split = next(name for name in ("train", "validation", "test")
                         if (output / name).exists())
            table = ds.dataset(output / split, format="parquet").to_table()
            self.assertEqual(table.num_columns, 58)
            self.assertNotIn("actual_discard", table.column_names)
            self.assertNotIn("all_last", table.column_names)

            self.assertEqual(
                set(map(tuple, table.column("scores_actor_relative").to_pylist())),
                {
                    (25000, 24000, 25000, 25000),
                    (25000, 25000, 25000, 24000),
                },
            )
            self.assertEqual(set(table.column("actor_placement").to_pylist()), {1})
            self.assertEqual(set(table.column("target_placement").to_pylist()), {4})
            self.assertEqual(set(table.column("actor_score_tied").to_pylist()), {True})
            self.assertEqual(set(table.column("target_score_tied").to_pylist()), {False})
            self.assertEqual(
                set(table.column("target_minus_actor_score").to_pylist()), {-1000}
            )
            self.assertEqual(set(table.column("actor_gap_above_missing").to_pylist()), {True})
            self.assertEqual(set(table.column("actor_gap_below").to_pylist()), {1000})
            self.assertEqual(set(table.column("target_gap_above").to_pylist()), {1000})
            self.assertEqual(set(table.column("target_gap_below_missing").to_pylist()), {True})
            self.assertEqual(set(table.column("actor_is_dealer").to_pylist()), {False})
            self.assertEqual(set(table.column("kyoku").to_pylist()), {1})
            self.assertEqual(set(table.column("honba").to_pylist()), {0})
            self.assertEqual(set(table.column("kyotaku").to_pylist()), {1})

    def test_dedup_split_and_parquet_partitions(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            output = root / "processed"
            raw.mkdir()
            for index in range(7):
                write_game(raw / f"game-{index}.jsonl", game_events(index * 100))
            write_game(raw / "duplicate.jsonl", game_events(0))

            manifest, duplicates = build_manifest(raw, seed=17)
            self.assertEqual(len(manifest), 7)
            self.assertEqual(len(duplicates), 1)
            self.assertEqual(
                {split: sum(item.split == split for item in manifest)
                 for split in ("train", "validation", "test")},
                {"train": 4, "validation": 1, "test": 2},
            )

            summary = extract_f1_dataset(
                raw, output, seed=17, batch_rows=20, progress_every_games=0
            )
            self.assertEqual(summary["invalid_games"], 0)
            self.assertEqual(summary["unique_games"], 7)
            self.assertEqual(set(summary["rows_by_split"]), {
                "train", "validation", "test"
            })
            for split in ("train", "validation", "test"):
                table = ds.dataset(output / split, format="parquet").to_table()
                self.assertGreater(table.num_rows, 0)
                self.assertEqual(set(table.column("split").to_pylist()), {split})
                self.assertTrue(all(
                    len(value) == 34
                    for value in table.column("visible_counts").to_pylist()
                ))
                self.assertTrue(all(
                    len(value) == 18
                    for value in table.column("suji_line_safe").to_pylist()
                ))
            with self.assertRaises(FileExistsError):
                extract_f1_dataset(
                    raw, output, seed=17, batch_rows=20,
                    progress_every_games=0,
                )


if __name__ == "__main__":
    unittest.main()
