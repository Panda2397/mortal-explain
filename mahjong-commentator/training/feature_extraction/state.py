"""Full-information MJAI replay for offline defensive labels only."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field

from evaluator.shanten import calculate_shanten, index_to_tile, tile_to_index


WINDS = ("E", "S", "W", "N")


def normalize(tile: str) -> str:
    return index_to_tile(tile_to_index(tile))


@dataclass
class PlayerState:
    hand: list[str] = field(default_factory=list)
    discards: list[dict] = field(default_factory=list)
    melds: list[dict] = field(default_factory=list)
    drawn_tile: str | None = None
    riichi_declared: bool = False
    riichi_accepted: bool = False
    riichi_tile: str | None = None
    riichi_event_index: int | None = None
    riichi_furiten: bool = False
    kuikae_forbidden: set[str] = field(default_factory=set)


class ReplayError(ValueError):
    pass


class FullInformationReplay:
    """Replay complete logs and expose separate public and privileged snapshots."""

    def __init__(self) -> None:
        self.round_index = -1
        self.event_index = -1
        self.players = [PlayerState() for _ in range(4)]
        self.public_tiles: list[str] = []
        self.dora_indicators: list[str] = []
        self.post_riichi_safe_tiles = {player: [] for player in range(4)}
        self.round_info: dict = {}
        self.global_discard_number = 0

    def _start_round(self, event: dict) -> None:
        tehais = event.get("tehais")
        if not isinstance(tehais, list) or len(tehais) != 4:
            raise ReplayError("start_kyoku must provide four starting hands")
        if any("?" in hand for hand in tehais):
            raise ReplayError("full-information starting hands are required")
        self.round_index += 1
        self.players = [PlayerState(hand=list(hand)) for hand in tehais]
        self.public_tiles = []
        self.dora_indicators = []
        self.post_riichi_safe_tiles = {player: [] for player in range(4)}
        self.global_discard_number = 0
        self.round_info = {
            "bakaze": event.get("bakaze"),
            "kyoku": event.get("kyoku"),
            "honba": event.get("honba", 0),
            "kyotaku": event.get("kyotaku", 0),
            "oya": event.get("oya"),
            "scores": deepcopy(event.get("scores")),
        }
        marker = event.get("dora_marker")
        if marker and marker != "?":
            self.dora_indicators.append(marker)
            self.public_tiles.append(marker)
        self._validate_inventory()

    def _validate_inventory(self) -> None:
        counts = Counter()
        for player in self.players:
            counts.update(tile_to_index(tile) for tile in player.hand)
        counts.update(tile_to_index(tile) for tile in self.public_tiles)
        invalid = [index_to_tile(i) for i, count in counts.items() if count > 4]
        if invalid:
            raise ReplayError(f"tile inventory exceeds four: {invalid}")

    def seat_wind(self, player: int) -> str:
        dealer = self.round_info.get("oya")
        if dealer not in range(4):
            raise ReplayError("round dealer is missing")
        return WINDS[(player - dealer) % 4]

    def structural_waits(self, player: int) -> set[str]:
        state = self.players[player]
        meld_count = len(state.melds)
        if calculate_shanten(state.hand, meld_count) != 0:
            return set()
        owned = Counter(tile_to_index(tile) for tile in state.hand)
        for meld in state.melds:
            owned.update(tile_to_index(tile) for tile in meld["tiles"])
        waits = set()
        for index in range(34):
            if owned[index] >= 4:
                continue
            tile = index_to_tile(index)
            if calculate_shanten(state.hand + [tile], meld_count) == -1:
                waits.add(tile)
        return waits

    def permanent_furiten(self, player: int, waits: set[str] | None = None) -> bool:
        waits = self.structural_waits(player) if waits is None else waits
        river = {normalize(item["tile"]) for item in self.players[player].discards}
        return bool(waits & river)

    def legal_candidates(self, actor: int) -> list[str]:
        state = self.players[actor]
        if state.riichi_accepted:
            if state.drawn_tile is None:
                raise ReplayError("accepted-Riichi discard has no drawn tile")
            candidates = [state.drawn_tile]
        else:
            candidates = list(dict.fromkeys(state.hand))
            candidates = [
                tile for tile in candidates
                if normalize(tile) not in state.kuikae_forbidden
            ]
        return sorted(candidates, key=lambda tile: (tile_to_index(tile), not tile.endswith("r")))

    def public_decision(self, actor: int) -> dict:
        return {
            "player": actor,
            "hand": self.players[actor].hand.copy(),
            "visible_tiles": self.public_tiles.copy(),
            "discards_by_player": {
                index: [item["tile"] for item in player.discards]
                for index, player in enumerate(self.players)
            },
            # Keep the ordered observable metadata needed by both training and
            # inference.  This snapshot is taken before the current discard,
            # so it cannot contain the action being predicted or future play.
            "discard_history_by_player": {
                index: deepcopy(player.discards)
                for index, player in enumerate(self.players)
            },
            "open_melds_by_player": {
                index: deepcopy(player.melds)
                for index, player in enumerate(self.players)
            },
            "meld_count_by_player": {
                index: len(player.melds)
                for index, player in enumerate(self.players)
            },
            "riichi_by_player": {
                index: {
                    "declared": player.riichi_declared,
                    "accepted": player.riichi_accepted,
                    "declaration_tile": player.riichi_tile,
                    "declaration_turn": (
                        next((
                            item["discard_index"] for item in player.discards
                            if item["is_riichi_discard"]
                        ), None)
                    ),
                }
                for index, player in enumerate(self.players)
            },
            "post_riichi_safe_tiles": deepcopy(self.post_riichi_safe_tiles),
            "turn": len(self.players[actor].discards) + 1,
            "global_discard_number": self.global_discard_number,
            "dora_indicators": self.dora_indicators.copy(),
            "round": deepcopy(self.round_info),
        }

    def privileged_target(self, target: int) -> dict:
        waits = self.structural_waits(target)
        permanent = self.permanent_furiten(target, waits)
        return {
            "hand": self.players[target].hand.copy(),
            "melds": deepcopy(self.players[target].melds),
            "actual_tenpai": calculate_shanten(
                self.players[target].hand,
                len(self.players[target].melds),
            ) == 0,
            "waits": waits,
            "permanent_furiten": permanent,
            "riichi_furiten": self.players[target].riichi_furiten,
        }

    def _remove(self, player: int, tile: str) -> None:
        try:
            self.players[player].hand.remove(tile)
        except ValueError as error:
            raise ReplayError(
                f"player {player} cannot remove {tile} from {self.players[player].hand}"
            ) from error

    def _record_passes(self, actor: int, tile: str) -> None:
        normalized = normalize(tile)
        for target, state in enumerate(self.players):
            if target == actor or not state.riichi_accepted:
                continue
            self.post_riichi_safe_tiles[target].append(tile)
            waits = self.structural_waits(target)
            if (
                normalized in waits
                and not self.permanent_furiten(target, waits)
                and not state.riichi_furiten
            ):
                # There is no intervening discard decision before a possible
                # hora response. If hora follows, the round ends; otherwise this
                # is persistent Riichi furiten for all later samples.
                state.riichi_furiten = True

    @staticmethod
    def _chi_kuikae(event: dict) -> set[str]:
        called = normalize(event["pai"])
        tiles = sorted(tile_to_index(tile) for tile in event["consumed"] + [event["pai"]])
        forbidden = {called}
        called_index = tile_to_index(called)
        if called_index == tiles[0] and tiles[-1] + 1 < 27 and (tiles[-1] + 1) // 9 == tiles[0] // 9:
            forbidden.add(index_to_tile(tiles[-1] + 1))
        elif called_index == tiles[-1] and tiles[0] - 1 >= 0 and (tiles[0] - 1) // 9 == tiles[-1] // 9:
            forbidden.add(index_to_tile(tiles[0] - 1))
        return forbidden

    def apply(self, event: dict) -> dict | None:
        """Apply one event, returning a pre-discard decision when applicable."""
        self.event_index += 1
        kind = event.get("type")
        if kind == "start_kyoku":
            self._start_round(event)
            return None
        if self.round_index < 0:
            return None

        if kind == "tsumo":
            actor = event["actor"]
            tile = event.get("pai")
            if tile == "?":
                raise ReplayError("full-information draws are required")
            self.players[actor].hand.append(tile)
            self.players[actor].drawn_tile = tile
            self.players[actor].kuikae_forbidden.clear()
            self._validate_inventory()
            return None

        if kind == "reach":
            self.players[event["actor"]].riichi_declared = True
            return None

        if kind == "reach_accepted":
            actor = event["actor"]
            state = self.players[actor]
            state.riichi_declared = True
            state.riichi_accepted = True
            state.riichi_event_index = self.event_index
            scores = self.round_info.get("scores")
            if not isinstance(scores, list) or len(scores) != 4:
                raise ReplayError("reach acceptance requires four public scores")
            if scores[actor] < 1000:
                raise ReplayError("reach acceptance would make score negative")
            scores[actor] -= 1000
            self.round_info["kyotaku"] = self.round_info.get("kyotaku", 0) + 1
            return None

        if kind == "dora":
            marker = event.get("dora_marker")
            if marker and marker != "?":
                self.dora_indicators.append(marker)
                self.public_tiles.append(marker)
                self._validate_inventory()
            return None

        if kind == "dahai":
            actor = event["actor"]
            tile = event["pai"]
            candidates = self.legal_candidates(actor)
            if tile not in candidates:
                raise ReplayError(
                    f"historical discard {tile} is not legal among {candidates}"
                )
            decision = {
                "event_index": self.event_index,
                "round_index": self.round_index,
                "actor": actor,
                "actual_discard": tile,
                "candidates": candidates,
                "public": self.public_decision(actor),
                "targets": [
                    target for target, state in enumerate(self.players)
                    if target != actor and state.riichi_accepted
                ],
                "privileged": {
                    target: self.privileged_target(target)
                    for target, state in enumerate(self.players)
                    if target != actor and state.riichi_accepted
                },
            }
            state = self.players[actor]
            self._remove(actor, tile)
            is_riichi = state.riichi_declared and state.riichi_tile is None
            if is_riichi:
                state.riichi_tile = tile
            state.discards.append({
                "tile": tile,
                "tsumogiri": bool(event.get("tsumogiri", False)),
                "is_riichi_discard": is_riichi,
                "discard_index": len(state.discards) + 1,
                "event_index": self.event_index,
            })
            state.drawn_tile = None
            state.kuikae_forbidden.clear()
            self.public_tiles.append(tile)
            self.global_discard_number += 1
            self._record_passes(actor, tile)
            self._validate_inventory()
            return decision

        if kind in {"chi", "pon"}:
            actor = event["actor"]
            for tile in event.get("consumed", []):
                self._remove(actor, tile)
                self.public_tiles.append(tile)
            meld = {
                "type": kind,
                "tiles": list(event.get("consumed", [])) + [event["pai"]],
                "open": True,
                "called_tile": event["pai"],
                "from_player": event.get("target"),
            }
            self.players[actor].melds.append(meld)
            self.players[actor].drawn_tile = None
            self.players[actor].kuikae_forbidden = (
                self._chi_kuikae(event) if kind == "chi"
                else {normalize(event["pai"])}
            )
            self._validate_inventory()
            return None

        if kind in {"daiminkan", "ankan", "kakan"}:
            actor = event["actor"]
            consumed = list(event.get("consumed", []))
            called = event.get("pai")
            removed = [called] if kind == "kakan" else consumed
            for tile in removed:
                if tile is None:
                    raise ReplayError(f"{kind} event is missing a tile")
                self._remove(actor, tile)
            newly_public = [called] if kind == "kakan" else consumed
            self.public_tiles.extend(tile for tile in newly_public if tile)
            meld = {
                "type": kind,
                "tiles": consumed + ([called] if called else []),
                "open": kind != "ankan",
                "called_tile": called,
                "from_player": event.get("target"),
            }
            if kind == "kakan":
                index = tile_to_index(called)
                previous = next((
                    item for item in self.players[actor].melds
                    if item["type"] == "pon"
                    and tile_to_index(item["tiles"][0]) == index
                ), None)
                if previous is None:
                    raise ReplayError("kakan has no matching pon")
                previous.update(meld)
            else:
                self.players[actor].melds.append(meld)
            self.players[actor].drawn_tile = None
            self._validate_inventory()
            return None

        return None
