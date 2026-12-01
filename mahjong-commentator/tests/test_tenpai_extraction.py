import unittest
from unittest import mock
from types import SimpleNamespace

from training.tenpai_extraction.features import _histogram, _recent, build_t2_row
from training.tenpai_extraction.labels import structural_tenpai_label


class TenpaiExtractionTests(unittest.TestCase):
    def test_structural_tenpai_label(self):
        tenpai = [
            "1m", "2m", "3m", "1p", "2p", "3p", "1s", "2s", "3s",
            "7s", "8s", "9s", "5m",
        ]
        noten = [
            "1m", "2m", "3m", "1p", "2p", "3p", "1s", "2s", "4s",
            "7s", "8s", "9s", "5m",
        ]
        replay = SimpleNamespace(players=[
            SimpleNamespace(hand=tenpai, melds=[]),
            SimpleNamespace(hand=noten, melds=[]),
        ])
        self.assertEqual(structural_tenpai_label(replay, 0), 1)
        self.assertEqual(structural_tenpai_label(replay, 1), 0)

    def test_behavior_summaries_use_only_supplied_history(self):
        history = [
            {"tile": "1m", "tsumogiri": False},
            {"tile": "1m", "tsumogiri": True},
            {"tile": "9p", "tsumogiri": True},
        ]
        self.assertEqual(sum(_histogram(history, tsumogiri=False)), 1)
        self.assertEqual(sum(_histogram(history, tsumogiri=True)), 2)
        suits, terminals, tsumogiri, repeated, run = _recent(history)
        self.assertEqual(suits, [2, 1, 0, 0])
        self.assertEqual((terminals, tsumogiri, repeated, run), (3, 2, 1, 2))

    def test_t2_discard_history_is_fixed_width_and_masked(self):
        history = [{"tile": "1m", "tsumogiri": False},
                   {"tile": "5pr", "tsumogiri": True}]
        with mock.patch(
            "training.tenpai_extraction.features.build_t1_row",
            return_value={"schema_version": "old"},
        ):
            row = build_t2_row(
                decision={"public": {"discard_history_by_player": {2: history}}},
                target=2,
            )
        self.assertEqual(len(row["target_discard_present"]), 21)
        self.assertEqual(row["target_discard_present"][:3], [True, True, False])
        self.assertEqual(row["target_discard_tile_indices"][:2], [0, 13])
        self.assertEqual(row["target_discard_tsumogiri"][:3], [False, True, False])


if __name__ == "__main__":
    unittest.main()
