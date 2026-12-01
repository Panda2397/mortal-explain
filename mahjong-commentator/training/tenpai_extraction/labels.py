"""Privileged tenpai labels. Never import these values into model features."""

from evaluator.shanten import calculate_shanten


def structural_tenpai_label(replay, target: int) -> int:
    player = replay.players[target]
    return int(calculate_shanten(player.hand, len(player.melds)) == 0)

