"""Per-opponent UCB selection among distinct heuristic styles."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from poker.agents.base import BaseAgent
from poker.agents.heuristic import (
    HeuristicAgent,
    HeuristicProfile,
    LOOSE_AGGRESSIVE_PROFILE,
    TIGHT_PASSIVE_PROFILE,
)
from poker.core.actions import Action
from poker.core.engine import LimitPokerState


@dataclass
class _Arm:
    count: int = 0
    reward: float = 0.0

    @property
    def mean(self) -> float:
        return self.reward / self.count if self.count else 0.0


@dataclass
class BanditAgent(BaseAgent):
    key = "bandit"
    label_tr = "Bandit Strategy Selector"
    learns_online = True
    description_tr = (
        "Uses UCB to learn which tight-passive, balanced, or loose-aggressive "
        "profile performs best against each opponent."
    )
    exploration: float = 1.4
    profiles: dict[str, HeuristicProfile] = field(
        default_factory=lambda: {
            "tight_passive": TIGHT_PASSIVE_PROFILE,
            "balanced": HeuristicProfile(),
            "loose_aggressive": LOOSE_AGGRESSIVE_PROFILE,
        }
    )
    _arms: dict[str, dict[str, _Arm]] = field(default_factory=dict, init=False, repr=False)
    _opponent_key: str = field(default="opponent", init=False, repr=False)
    _selected: str | None = field(default=None, init=False, repr=False)
    _adaptive: bool = field(default=True, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.profiles:
            raise ValueError("bandit icin en az bir strateji profili gerekli")
        if self.exploration < 0:
            raise ValueError("exploration negatif olamaz")

    def set_opponent(self, opponent_key: str) -> None:
        self._opponent_key = opponent_key

    def set_adaptive(self, enabled: bool) -> None:
        self._adaptive = enabled

    def _select(self, rng: random.Random) -> str:
        arms = self._arms.setdefault(
            self._opponent_key, {name: _Arm() for name in self.profiles}
        )
        untried = [name for name, arm in arms.items() if arm.count == 0]
        if untried:
            return untried[rng.randrange(len(untried))]

        total = sum(arm.count for arm in arms.values())
        scores = {
            name: arm.mean
            + self.exploration * math.sqrt(math.log(total) / arm.count)
            for name, arm in arms.items()
        }
        best = max(scores.values())
        tied = sorted(name for name, score in scores.items() if score == best)
        return tied[rng.randrange(len(tied))]

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        if self._selected is None:
            self._selected = (
                self._select(rng) if self._adaptive else "balanced"
            )
        heuristic = HeuristicAgent(profile=self.profiles[self._selected])
        return heuristic.act(state, player, rng)

    def observe_result(self, value: float) -> None:
        if self._selected is None:
            return
        if not self._adaptive:
            self._selected = None
            return
        arms = self._arms.setdefault(
            self._opponent_key, {name: _Arm() for name in self.profiles}
        )
        arm = arms[self._selected]
        arm.count += 1
        arm.reward += float(value)
        self._selected = None

    def learning_summary(self) -> dict:
        return {
            opponent: {
                name: {"hands": arm.count, "mean_return": round(arm.mean, 4)}
                for name, arm in arms.items()
            }
            for opponent, arms in self._arms.items()
        }

    def persistence_state(self) -> dict:
        return {
            "arms": {
                opponent: {
                    name: {"count": arm.count, "reward": arm.reward}
                    for name, arm in arms.items()
                }
                for opponent, arms in self._arms.items()
            },
            "opponent_key": self._opponent_key,
            "selected": self._selected,
            "adaptive": self._adaptive,
        }

    def restore_persistence_state(self, data: dict) -> None:
        self._arms = {
            opponent: {
                name: _Arm(count=arm["count"], reward=arm["reward"])
                for name, arm in arms.items()
            }
            for opponent, arms in data["arms"].items()
        }
        self._opponent_key = data["opponent_key"]
        self._selected = data["selected"]
        self._adaptive = data["adaptive"]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        selected = self._selected or "undetermined"
        profile_names = {
            "tight_passive": "Tight-Passive",
            "balanced": "Balanced",
            "loose_aggressive": "Loose-Aggressive",
        }
        selected_label = profile_names.get(selected, selected)
        arms = self._arms.get(self._opponent_key, {})
        tried = arms.get(selected)
        observations = tried.count if tried else 0
        return (
            f"The UCB strategy selector chose the '{selected_label}' profile "
            f"({observations} previous hands); {action.kind.value} was chosen using this profile."
        )
