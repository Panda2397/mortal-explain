"""Terminal interface for replay navigation and grounded coaching."""

import argparse
import json
import os
import shlex
import sys
from pathlib import Path

from interact.coach import InteractiveCoach
from interact.evidence import (
    build_turn_evidence,
    format_turn_summary,
    rank_discards_by_yaku_coverage,
    rank_discards_for_yaku,
    rank_efficiency_discards,
)
from interact.session import ReplaySession
from evaluator.shanten import tile_to_index


HELP = """Commands:
  show                 Show hand, efficiency and nearby yaku
  yaku                 Show the current discard's yaku JSON
  candidates           List all discard candidates
  defense [TILE]       Show defensive evidence for all candidates or one tile
  recommend [N]        Top N efficient discards with yaku and ukeire (default 5)
  compare TILE         Show deterministic comparison evidence for TILE
  common-yaku          Rank discards by nearby yaku routes preserved
  yaku-discard YAKU    Rank discards for one yaku route
  ask QUESTION         Ask the grounded Ollama coach
  explain              Ask why the actual discard differs from the alternative
  next / previous      Navigate decisions
  turn NUMBER          Go to a one-based decision number
  evidence [TILE]      Print compact LLM evidence JSON
  clear                Clear conversation history
  help                 Show commands
  quit                 Exit
"""


RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
CYAN = "\033[36m"
_COLOR_ENABLED = False


def _set_color_enabled(enabled: bool) -> None:
    global _COLOR_ENABLED
    _COLOR_ENABLED = enabled


def _paint(text, *styles):
    value = str(text)
    if not _COLOR_ENABLED or not styles:
        return value
    return "".join(styles) + value + RESET


def _colorize_help(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line == "Commands:":
            lines.append(_paint(line, BOLD, CYAN))
        elif line.startswith("  ") and line.strip():
            command, separator, description = line.strip().partition(" ")
            lines.append("  " + _paint(command, CYAN) + separator + description)
        else:
            lines.append(line)
    return "\n".join(lines)


def _colorize_summary(summary: str) -> str:
    lines = []
    for line in summary.splitlines():
        if line == "=====":
            lines.append(_paint(line, DIM, CYAN))
        elif line.startswith("Decision "):
            lines.append(_paint(line, BOLD, CYAN))
        elif line.startswith("Hand:") or line.startswith("Open melds:"):
            lines.append(_paint(line, CYAN))
        elif line.startswith("Opponent ") and " discards:" in line:
            lines.append(_paint(line, BLUE))
        elif line.startswith("Efficiency alternative:"):
            lines.append(_paint(line, BOLD, GREEN))
        elif line.startswith("Efficiency:"):
            lines.append(_paint(line, YELLOW))
        elif line.startswith(("Established components:", "Validated yaku-tenpai:")):
            lines.append(_paint(line, GREEN if not line.endswith("none") else DIM))
        elif line.startswith("Tenpai legality:"):
            style = YELLOW if "no-yaku" in line else GREEN
            lines.append(_paint(line, style))
        elif line == "Nearby yaku:":
            lines.append(_paint(line, BOLD, MAGENTA))
        elif line == "Yaku recommended discard:":
            lines.append(_paint(line, BOLD, GREEN))
        elif line.startswith("  "):
            if "(exact)" in line or "scorer_validated" in line:
                style = GREEN
            elif "(lower_bound)" in line:
                style = YELLOW
            elif "(heuristic)" in line:
                style = MAGENTA
            elif "impossible" in line:
                style = RED
            else:
                style = BLUE
            lines.append(_paint(line, style))
        else:
            lines.append(line)
    return "\n".join(lines)


def parser():
    value = argparse.ArgumentParser(description="Interactive Mahjong replay coach")
    source = value.add_mutually_exclusive_group(required=True)
    source.add_argument("--log", type=Path, help="Raw MJAI JSONL log")
    source.add_argument("--decisions", type=Path, help="Processed decisions JSON")
    value.add_argument("--player", type=int, default=0)
    value.add_argument("--model", default="qwen3:8b")
    value.add_argument("--no-llm", action="store_true", help="Disable ask/explain")
    value.add_argument(
        "--no-color", action="store_true",
        help="Disable ANSI colors (also disabled by NO_COLOR or redirected output)",
    )
    return value


def print_candidates(decision):
    for candidate in decision["all_candidates"]:
        is_actual = candidate["discard"] == decision["actual_discard"]
        is_best = candidate["discard"] == decision["best_efficiency_discard"]
        marker = "*" if is_actual else " "
        line = (f"{marker} {candidate['discard']:>3}  shanten={candidate['shanten']} "
                f"ukeire={candidate['ukeire']}")
        print(_paint(line, BOLD, GREEN) if is_best else
              _paint(line, YELLOW) if is_actual else line)


def print_yaku_coverage(decision):
    print(_paint(
        "Exploratory routes (ordinary shanten first; evidence classes are not equivalent):",
        BOLD, CYAN,
    ))
    for row in rank_discards_by_yaku_coverage(decision):
        validated = ",".join(row["validated_yaku"]) or "-"
        exact = ",".join(row["exact_routes"]) or "-"
        bounded = ",".join(row["bounded_routes"]) or "-"
        heuristic = ",".join(row["heuristic_routes"]) or "-"
        print(
            f"{row['discard']:>3}  "
            f"validated={_paint(validated, GREEN)} "
            f"exact={_paint(exact, GREEN)} "
            f"bounded={_paint(bounded, YELLOW)} "
            f"heuristic={_paint(heuristic, MAGENTA)} "
            f"ordinary={row['ordinary_shanten']}/{row['ordinary_ukeire']}"
        )


def print_yaku_discards(decision, yaku):
    rows = rank_discards_for_yaku(decision, yaku)
    for row in rows:
        blockers = "; ".join(
            f"{blocker.get('type', 'blocker')}:"
            f"{blocker.get('reason', 'unspecified')}"
            for blocker in row["yaku_blockers"]
        ) or "-"
        line = (f"{row['discard']:>3}  yaku={row['yaku_shanten']} "
              f"({row['measurement']}) ukeire={row['yaku_ukeire']} "
              f"[{row['ukeire_kind']}] "
              + (f"estimated={row['estimated_improving_draws']} "
                 if row['estimated_improving_draws'] else "")
              +
              f"{row['feasibility']} ordinary="
              f"{row['ordinary_shanten']}/{row['ordinary_ukeire']} "
              f"blockers={blockers}")
        if row["feasibility"] == "impossible":
            style = RED
        elif row["measurement"] == "exact":
            style = GREEN
        elif row["measurement"] == "lower_bound":
            style = YELLOW
        else:
            style = MAGENTA
        print(_paint(line, style))


def print_recommendations(decision, limit=5):
    for index, row in enumerate(rank_efficiency_discards(decision, limit)):
        yaku = ", ".join(row["yaku"]) or "none"
        effective = " ".join(row["effective_tiles"]) or "none"
        line = (f"{row['shanten']} shanten: discard {row['discard']} -> "
                f"[{yaku}] [{effective}] [{row['ukeire']}]")
        print(_paint(line, BOLD, GREEN) if index == 0 else _paint(line, CYAN))


def _defense_label_parts(opponent: dict) -> list[tuple[str, str]]:
    labels = []
    if opponent.get("genbutsu"):
        labels.append(("Genbutsu", "genbutsu"))
    suji = opponent.get("suji", {}).get("status")
    if suji in {"partial", "full"}:
        labels.append((f"{suji.title()} Suji", "suji"))
    if opponent.get("kabe", {}).get("blocked_patterns"):
        labels.append(("Kabe", "kabe"))
    if opponent.get("one_chance", {}).get("affected_patterns"):
        labels.append(("One Chance", "one_chance"))
    return labels


def _colored_defense_term(label: str, kind: str) -> str:
    styles = {
        "genbutsu": (BOLD, GREEN),
        "suji": (BOLD, CYAN),
        "kabe": (BLUE,),
        "one_chance": (BOLD, MAGENTA),
    }
    return _paint(label, *styles[kind])


def _defense_labels(opponent: dict) -> str:
    parts = _defense_label_parts(opponent)
    if not parts:
        return _paint("No detected protection", DIM)
    return ", ".join(
        _colored_defense_term(label, kind) for label, kind in parts
    )


def _risk_percent(opponent: dict) -> str:
    risk = opponent.get("risk_estimate", {}).get("deal_in_probability")
    return "?" if risk is None else f"{100 * risk:.1f}%"


def _plain_defense_labels(opponent: dict) -> str:
    parts = _defense_label_parts(opponent)
    return ", ".join(label for label, _ in parts) or "No detected protection"


def print_defense(decision, tile=None):
    candidates = decision.get("all_candidates", [])
    if tile is None:
        opponent_ids = [
            player for player in range(4) if player != decision["player"]
        ]
        rows = []
        for candidate in candidates:
            by_player = {
                item["player_id"]: item
                for item in candidate.get("defense", {}).get("opponents", [])
            }
            rows.append((candidate, by_player))
        widths = [max(4, *(len(item[0]["discard"]) for item in rows))]
        widths.extend(
            max(
                len(f"Opponent {player}"),
                *(len(f"{_risk_percent(by_player.get(player, {}))} "
                       f"{_plain_defense_labels(by_player.get(player, {}))}")
                  for _, by_player in rows),
            )
            for player in opponent_ids
        )
        header = ["Tile".ljust(widths[0])] + [
            f"Opponent {player}".ljust(widths[index + 1])
            for index, player in enumerate(opponent_ids)
        ]
        print(" | ".join(header))
        print(" | ".join("-" * width for width in widths))
        for candidate, by_player in rows:
            cells = [candidate["discard"].ljust(widths[0])]
            for index, player in enumerate(opponent_ids):
                item = by_player.get(player, {})
                plain = f"{_risk_percent(item)} {_plain_defense_labels(item)}"
                padding = widths[index + 1] - len(plain)
                cells.append(f"{_risk_percent(item)} {_defense_labels(item)}" + " " * padding)
            print(" | ".join(cells))
        return

    try:
        requested = tile_to_index(tile)
    except ValueError:
        candidate = None
    else:
        candidate = next((
            item for item in candidates
            if tile_to_index(item["discard"]) == requested
        ), None)
    if candidate is None:
        print(f"No candidate discard {tile}")
        return
    defense = candidate.get("defense")
    if not defense:
        print("This processed decision has no defensive analysis; rebuild it or use --log.")
        return
    print("---------- | --------------------------------------------------")
    print(
        f"Tile: {candidate['discard']} (normalized {defense['normalized_tile']}) | "
        f"visible={defense['visible_copies']} | "
        f"unaccounted={defense['unaccounted_copies']}"
    )
    for opponent in defense["opponents"]:
        riichi = opponent["riichi"]
        status = "accepted" if riichi["accepted"] else (
            "declared" if riichi["declared"] else "no"
        )
        print("---------- | --------------------------------------------------")
        print(f"Opponent {opponent['player_id']}:")
        risk = opponent.get("risk_estimate", {})
        if risk:
            print(
                "  Estimated deal-in: "
                f"{100 * risk['deal_in_probability']:.1f}% "
                f"(tenpai {100 * risk['tenpai_probability']:.1f}% x "
                f"danger-if-tenpai {100 * risk['conditional_deal_in_probability']:.1f}%)"
            )
            print(
                f"    Basis: {risk['base_danger_kind']}, "
                f"{risk['tenpai_basis']}, calls={risk['opponent_meld_count']}; "
                "Houou heuristic, not calibrated"
            )
        print(f"  Riichi: {status}")
        if riichi["declared"]:
            print(
                f"    Declaration: tile={riichi['declaration_tile']} "
                f"turn={riichi['declaration_turn']}"
            )
        genbutsu_value = _paint(
            "yes" if opponent["genbutsu"] else "no",
            BOLD, GREEN if opponent["genbutsu"] else DIM,
        )
        print(f"  {_paint('Genbutsu', BOLD, GREEN)}: {genbutsu_value}")
        suji = opponent["suji"]
        print(
            f"  {_paint('Suji', BOLD, CYAN)}: "
            f"{_paint(suji['status'], CYAN)}"
        )
        if suji["supporting_tiles"]:
            print(f"    Supporting tiles: {' '.join(suji['supporting_tiles'])}")
        kabe = opponent["kabe"]
        print(
            "  Kabe: " + (
                " ".join(kabe["supporting_tiles"])
                if kabe["supporting_tiles"] else "none"
            )
        )
        for pattern in kabe["blocked_patterns"]:
            print(
                f"    Blocked {pattern['kind']}: "
                f"{'-'.join(pattern['required_tiles'])} "
                f"by {' '.join(pattern['blocked_by'])}"
            )
        one = opponent["one_chance"]
        print(
            f"  {_paint('One Chance', BOLD, MAGENTA)}: " + (
                " ".join(one["supporting_tiles"])
                if one["supporting_tiles"] else "none"
            )
        )
        for pattern in one["affected_patterns"]:
            print(
                f"    Affected {pattern['kind']}: "
                f"{'-'.join(pattern['required_tiles'])} "
                f"by {' '.join(pattern['limited_by'])}"
            )
        remaining = [
            "-".join(pattern["required_tiles"])
            for pattern in kabe["remaining_sequence_patterns"]
        ]
        print(f"  Remaining sequence patterns: {', '.join(remaining) or 'none'}")
    print("---------- | --------------------------------------------------")


def main(argv=None):
    args = parser().parse_args(argv)
    _set_color_enabled(
        not args.no_color
        and "NO_COLOR" not in os.environ
        and sys.stdout.isatty()
    )
    session = (
        ReplaySession.from_mjai(args.log, args.player)
        if args.log else ReplaySession.from_processed(args.decisions)
    )
    coach = None if args.no_llm else InteractiveCoach(args.model)
    print(_paint(f"Loaded {len(session)} decisions. Current decision is 1.", BOLD, GREEN))
    print(_colorize_help(HELP))
    print(_colorize_summary(format_turn_summary(session.current)))
    while True:
        try:
            raw = input(_paint("mahjong> ", BOLD, CYAN)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        command, _, rest = raw.partition(" ")
        command = command.lower()
        try:
            if command in {"quit", "exit", "q"}:
                break
            if command == "help":
                print(_colorize_help(HELP))
            elif command == "show":
                print(_colorize_summary(format_turn_summary(session.current)))
            elif command == "yaku":
                analysis = session.current["actual_evaluation"].get("yaku_analysis")
                if analysis is None:
                    print("This processed decision has no yaku analysis; rebuild it or use --log.")
                else:
                    print(json.dumps(analysis.get("yaku", {}), indent=2))
            elif command == "candidates":
                print_candidates(session.current)
            elif command == "defense":
                tile = shlex.split(rest)[0] if rest.strip() else None
                print_defense(session.current, tile)
            elif command in {"recommend", "recommendations"}:
                limit = int(rest) if rest.strip() else 5
                if limit < 1:
                    raise ValueError("recommendation count must be at least 1")
                print_recommendations(session.current, limit)
            elif command == "common-yaku":
                print_yaku_coverage(session.current)
            elif command == "yaku-discard":
                if not rest.strip():
                    print("Usage: yaku-discard YAKU (example: yaku-discard tanyao)")
                else:
                    print_yaku_discards(session.current, rest.strip())
            elif command == "next":
                print(_colorize_summary(format_turn_summary(session.move(1))))
            elif command in {"previous", "prev"}:
                print(_colorize_summary(format_turn_summary(session.move(-1))))
            elif command == "turn":
                print(_colorize_summary(format_turn_summary(session.go(int(rest) - 1))))
            elif command in {"compare", "evidence"}:
                tile = shlex.split(rest)[0] if rest.strip() else None
                if tile and session.candidate(tile) is None:
                    print(f"No candidate discard {tile}")
                else:
                    print(json.dumps(build_turn_evidence(session.current, tile),
                                     ensure_ascii=False, indent=2))
            elif command in {"ask", "explain"}:
                if coach is None:
                    print("LLM is disabled; restart without --no-llm.")
                    continue
                question = rest if command == "ask" else (
                    "Explain this discard, its efficiency alternative, and the "
                    "important confirmed or nearby yaku trade-offs."
                )
                if not question.strip():
                    print("Usage: ask QUESTION")
                else:
                    print(coach.ask(session.current, question))
            elif command == "clear":
                if coach:
                    coach.clear_history()
                print("Conversation history cleared.")
            else:
                print("Unknown command. Type help.")
        except (IndexError, ValueError) as error:
            print(_paint(f"Error: {error}", BOLD, RED))


if __name__ == "__main__":
    main()
