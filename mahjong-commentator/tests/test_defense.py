import io
import unittest
from contextlib import redirect_stdout

from evaluator.defend import (
    analyze_defense_candidate,
    enumerate_sequence_wait_patterns,
    visible_tile_counts,
)
from evaluator.shanten import tile_to_index
from interact.cli import _set_color_enabled, print_defense
from interact.session import ReplaySession
from parser.mjai_parser import MJAIParser


def decision(candidate="4m", *, visible=(), rivers=None, player=0):
    return {
        "player": player,
        "hand": [candidate],
        "visible_tiles": list(visible),
        "discards_by_player": rivers or {0: [], 1: [], 2: [], 3: []},
        "riichi_by_player": {},
        "post_riichi_safe_tiles": {},
        "turn": 8,
        "meld_count_by_player": {},
        "dora_indicators": [],
    }


def opponent(result, player=1):
    return next(item for item in result["opponents"] if item["player_id"] == player)


class WaitPatternTests(unittest.TestCase):
    def test_five_has_two_ryanmen_and_one_kanchan_pattern(self):
        patterns = enumerate_sequence_wait_patterns("5m")
        self.assertEqual(
            [(p["kind"], p["required_tiles"]) for p in patterns],
            [
                ("ryanmen", ["3m", "4m"]),
                ("kanchan", ["4m", "6m"]),
                ("ryanmen", ["6m", "7m"]),
            ],
        )

    def test_honor_has_no_sequence_patterns(self):
        self.assertEqual(enumerate_sequence_wait_patterns("E"), [])

    def test_terminal_includes_ryanmen_but_not_impossible_sequences(self):
        patterns = enumerate_sequence_wait_patterns("1s")
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0]["required_tiles"], ["2s", "3s"])


class GenbutsuAndSujiTests(unittest.TestCase):
    def test_genbutsu_is_opponent_specific(self):
        value = analyze_defense_candidate(decision(
            "5m", rivers={0: [], 1: ["5m"], 2: [], 3: ["4m"]}
        ), "5m")
        self.assertTrue(opponent(value, 1)["genbutsu"])
        self.assertFalse(opponent(value, 2)["genbutsu"])
        self.assertFalse(opponent(value, 3)["genbutsu"])

    def test_red_and_ordinary_five_are_same_for_furiten(self):
        value = analyze_defense_candidate(decision(
            "5mr", rivers={0: [], 1: ["5m"], 2: [], 3: []}
        ), "5mr")
        self.assertTrue(opponent(value)["genbutsu"])
        self.assertEqual(value["normalized_tile"], "5m")

    def test_middle_suji_is_partial_then_full(self):
        partial = analyze_defense_candidate(decision(
            "4m", rivers={0: [], 1: ["1m"], 2: [], 3: []}
        ), "4m")
        full = analyze_defense_candidate(decision(
            "4m", rivers={0: [], 1: ["1m", "7m"], 2: [], 3: []}
        ), "4m")
        self.assertEqual(opponent(partial)["suji"]["status"], "partial")
        self.assertEqual(opponent(full)["suji"]["status"], "full")

    def test_four_protects_one_and_seven_in_each_suit(self):
        for suit in "mps":
            rivers = {0: [], 1: [f"4{suit}"], 2: [], 3: []}
            for rank in (1, 7):
                value = analyze_defense_candidate(
                    decision(f"{rank}{suit}", rivers=rivers), f"{rank}{suit}"
                )
                self.assertEqual(opponent(value)["suji"]["status"], "full")

    def test_no_cross_suit_suji_and_honor_not_applicable(self):
        cross = analyze_defense_candidate(decision(
            "1p", rivers={0: [], 1: ["4m"], 2: [], 3: []}
        ), "1p")
        honor = analyze_defense_candidate(decision("E"), "E")
        self.assertEqual(opponent(cross)["suji"]["status"], "none")
        self.assertEqual(opponent(honor)["suji"]["status"], "not_applicable")


class KabeAndOneChanceTests(unittest.TestCase):
    def test_four_visible_blocks_only_patterns_requiring_wall(self):
        value = analyze_defense_candidate(
            decision("5m", visible=["3m"] * 4), "5m"
        )
        kabe = opponent(value)["kabe"]
        self.assertEqual(kabe["supporting_tiles"], ["3m"])
        self.assertEqual(len(kabe["blocked_patterns"]), 1)
        self.assertEqual(len(kabe["remaining_sequence_patterns"]), 2)

    def test_three_visible_is_one_chance_not_kabe(self):
        value = analyze_defense_candidate(
            decision("5m", visible=["6m"] * 3), "5m"
        )
        item = opponent(value)
        self.assertEqual(item["kabe"]["supporting_tiles"], [])
        self.assertEqual(item["one_chance"]["supporting_tiles"], ["6m"])
        self.assertEqual(len(item["one_chance"]["affected_patterns"]), 2)

    def test_four_visible_is_kabe_and_not_one_chance(self):
        value = analyze_defense_candidate(
            decision("5m", visible=["6m"] * 4), "5m"
        )
        item = opponent(value)
        self.assertEqual(item["kabe"]["supporting_tiles"], ["6m"])
        self.assertEqual(item["one_chance"]["supporting_tiles"], [])

    def test_two_visible_is_neither_and_honors_are_not_walls(self):
        value = analyze_defense_candidate(
            decision("5m", visible=["6m"] * 2 + ["E"] * 4), "5m"
        )
        item = opponent(value)
        self.assertEqual(item["kabe"]["supporting_tiles"], [])
        self.assertEqual(item["one_chance"]["supporting_tiles"], [])


class VisibilityTests(unittest.TestCase):
    def test_red_fives_normalize_and_candidate_is_not_added_twice(self):
        value = analyze_defense_candidate(
            decision("5mr", visible=["5m", "5mr"]), "5mr"
        )
        self.assertEqual(value["visible_copies"], 3)
        self.assertEqual(value["unaccounted_copies"], 1)

    def test_invalid_visible_count_is_reported_not_clamped(self):
        with self.assertRaisesRegex(ValueError, "exceeds four"):
            visible_tile_counts(["3m"], ["3m"] * 4)

    def test_dora_indicator_and_concealed_kan_tiles_are_visible(self):
        parser = MJAIParser(player_id=0)
        parser.start_round({
            "type": "start_kyoku", "oya": 0, "dora_marker": "7p",
            "tehais": [["1m"]] + [["?"]] * 3,
        })
        parser.process_kan({
            "type": "ankan", "actor": 2, "consumed": ["N"] * 4,
        })
        counts = visible_tile_counts(parser.hand, parser.known_public_tiles)
        self.assertEqual(counts[tile_to_index("7p")], 1)
        self.assertEqual(counts[tile_to_index("N")], 4)

    def test_called_discard_remains_genbutsu_without_double_counting(self):
        parser = MJAIParser(player_id=0)
        parser.hand = ["5p"]
        parser.process_discard({"type": "dahai", "actor": 1, "pai": "5p"})
        parser.process_call({
            "type": "pon", "actor": 2, "target": 1,
            "pai": "5p", "consumed": ["5p", "5p"],
        })
        source = decision(
            "5p", visible=parser.known_public_tiles,
            rivers=parser.discards_by_player,
        )
        value = analyze_defense_candidate(source, "5p")
        self.assertEqual(value["visible_copies"], 4)
        self.assertTrue(opponent(value, 1)["genbutsu"])


class RiichiParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = MJAIParser(player_id=0)
        self.parser.hand = ["1m"]

    def test_declaration_acceptance_tile_turn_and_post_riichi_pass(self):
        self.parser.process_reach({"type": "reach", "actor": 1})
        self.parser.process_discard({"type": "dahai", "actor": 1, "pai": "6p"})
        self.parser.process_reach_accepted({"type": "reach_accepted", "actor": 1})
        self.parser.process_discard({"type": "dahai", "actor": 2, "pai": "5mr"})
        self.parser.process_discard({"type": "dahai", "actor": 0, "pai": "1m"})
        state = self.parser.decisions[-1]["riichi_by_player"][1]
        self.assertTrue(state["declared"])
        self.assertTrue(state["accepted"])
        self.assertEqual(state["declaration_tile"], "6p")
        self.assertEqual(state["declaration_turn"], 1)
        self.assertEqual(
            self.parser.decisions[-1]["post_riichi_safe_tiles"][1], ["5mr"]
        )

    def test_multiple_riichi_and_round_reset(self):
        self.parser.process_reach({"type": "reach", "actor": 1})
        self.parser.process_reach({"type": "reach", "actor": 3})
        self.assertTrue(self.parser.riichi_by_player[1]["declared"])
        self.assertTrue(self.parser.riichi_by_player[3]["declared"])
        self.parser.start_round({
            "type": "start_kyoku", "oya": 0, "tehais": [["1m"]] + [["?"]] * 3,
        })
        self.assertFalse(any(
            state["declared"] for state in self.parser.riichi_by_player.values()
        ))

    def test_state_before_declaration_has_no_riichi(self):
        self.parser.process_discard({"type": "dahai", "actor": 0, "pai": "1m"})
        self.assertFalse(
            self.parser.decisions[-1]["riichi_by_player"][1]["declared"]
        )

    def test_future_discard_does_not_leak_into_earlier_decision(self):
        self.parser.process_reach({"type": "reach", "actor": 1})
        self.parser.process_discard({"type": "dahai", "actor": 1, "pai": "6p"})
        self.parser.process_reach_accepted({"type": "reach_accepted", "actor": 1})
        self.parser.process_discard({"type": "dahai", "actor": 0, "pai": "1m"})
        earlier = self.parser.decisions[-1]
        self.parser.process_discard({"type": "dahai", "actor": 2, "pai": "5m"})
        self.assertEqual(earlier["post_riichi_safe_tiles"][1], [])
        self.assertEqual(self.parser.post_riichi_safe_tiles[1], ["1m", "5m"])

    def test_opponent_meld_count_is_captured_in_next_decision(self):
        self.parser.process_call({
            "type": "pon", "actor": 2, "target": 1,
            "pai": "5p", "consumed": ["5p", "5p"],
        })
        self.parser.process_discard({"type": "dahai", "actor": 0, "pai": "1m"})
        self.assertEqual(
            self.parser.decisions[-1]["meld_count_by_player"][2], 1
        )


class IntegrationAndCliTests(unittest.TestCase):
    def test_houou_risk_combines_tenpai_and_conditional_danger(self):
        source = decision("4m")
        source["meld_count_by_player"] = {1: 1}
        risk = opponent(analyze_defense_candidate(source, "4m"))["risk_estimate"]
        self.assertAlmostEqual(risk["tenpai_probability"], 0.27)
        self.assertAlmostEqual(risk["conditional_deal_in_probability"], 0.08)
        self.assertAlmostEqual(risk["deal_in_probability"], 0.0216)

    def test_riichi_genbutsu_is_zero_risk(self):
        source = decision("4m", rivers={0: [], 1: ["4m"], 2: [], 3: []})
        source["riichi_by_player"] = {1: {"declared": True, "accepted": True}}
        risk = opponent(analyze_defense_candidate(source, "4m"))["risk_estimate"]
        self.assertEqual(risk["tenpai_probability"], 1.0)
        self.assertEqual(risk["deal_in_probability"], 0.0)

    def test_three_opponents_can_have_different_evidence(self):
        source = decision(
            "4m",
            visible=["3m"] * 4,
            rivers={0: [], 1: ["4m"], 2: ["1m"], 3: []},
        )
        value = analyze_defense_candidate(source, "4m")
        self.assertEqual(len(value["opponents"]), 3)
        self.assertTrue(opponent(value, 1)["genbutsu"])
        self.assertEqual(opponent(value, 2)["suji"]["status"], "partial")
        self.assertTrue(opponent(value, 3)["kabe"]["blocked_patterns"])

    def test_cli_summary_and_detail_preserve_overlapping_features(self):
        defense = analyze_defense_candidate(decision(
            "4m", visible=["3m"] * 4,
            rivers={0: [], 1: ["4m", "1m"], 2: [], 3: []},
        ), "4m")
        evaluated = {
            "player": 0,
            "all_candidates": [{"discard": "4m", "defense": defense}],
        }
        output = io.StringIO()
        with redirect_stdout(output):
            print_defense(evaluated)
            print_defense(evaluated, "4m")
        text = output.getvalue()
        self.assertIn("Genbutsu, Partial Suji, Kabe", text)
        self.assertIn("Remaining sequence patterns", text)
        self.assertIn("- | -", text)
        self.assertIn("---------- |", text)

    def test_cli_colors_genbutsu_suji_and_one_chance(self):
        defense = analyze_defense_candidate(decision(
            "4m", visible=["3m"] * 3,
            rivers={0: [], 1: ["4m", "1m"], 2: [], 3: []},
        ), "4m")
        evaluated = {
            "player": 0,
            "all_candidates": [{"discard": "4m", "defense": defense}],
        }
        output = io.StringIO()
        try:
            _set_color_enabled(True)
            with redirect_stdout(output):
                print_defense(evaluated)
                print_defense(evaluated, "4m")
        finally:
            _set_color_enabled(False)
        text = output.getvalue()
        self.assertIn("\033[1m\033[32mGenbutsu", text)
        self.assertIn("\033[1m\033[36mPartial Suji", text)
        self.assertIn("\033[1m\033[35mOne Chance", text)

    def test_navigation_returns_same_cached_defensive_evidence(self):
        value = {"player": 0, "all_candidates": [{"discard": "4m"}]}
        session = ReplaySession([value])
        session._cache[0] = value
        first = session.current
        self.assertIs(first, session.go(0))


if __name__ == "__main__":
    unittest.main()
