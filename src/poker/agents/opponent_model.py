"""Observed-action opponent model layered over the readable heuristic policy."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

from poker.agents.heuristic import HeuristicAgent, HeuristicProfile
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState


@dataclass
class OpponentModelAgent(HeuristicAgent):
    key = "opponent_model"
    label_tr = "Opponent Model"
    learns_online = True
    description_tr = (
        "Tracks how often opponents fold and play aggressively, then adjusts "
        "betting and calling thresholds based on those tendencies."
    )
    observations: dict[str, Counter[ActionKind]] = field(default_factory=dict, init=False)
    opponent_key: str = field(default="opponent", init=False)
    adaptive: bool = field(default=True, init=False)

    def set_opponent(self, opponent_key: str) -> None:
        self.opponent_key = opponent_key

    def set_adaptive(self, enabled: bool) -> None:
        self.adaptive = enabled

    def observe_opponent_action(self, action: Action, opponent_key: str) -> None:
        if not self.adaptive:
            return
        counts = self.observations.setdefault(opponent_key, Counter())
        counts[action.kind] += 1

    def _modeled_profile(self) -> tuple[HeuristicProfile, int, float, float]:
        counts = self.observations.get(self.opponent_key, Counter())
        total = sum(counts.values())
        denominator = total + len(ActionKind)
        fold_rate = (counts[ActionKind.FOLD] + 1) / denominator
        aggression_rate = (
            counts[ActionKind.BET] + counts[ActionKind.RAISE] + 2
        ) / denominator

        aggression_boost = max(0.0, fold_rate - 1 / len(ActionKind)) * 0.8
        call_boost = max(0.0, aggression_rate - 2 / len(ActionKind)) * 0.75
        profile = HeuristicProfile(
            aggression=tuple(
                min(1.0, probability + aggression_boost)
                for probability in self.profile.aggression
            ),
            call=tuple(
                min(1.0, probability + call_boost)
                for probability in self.profile.call
            ),
            raise_pair=self.profile.raise_pair,
        )
        return profile, total, fold_rate, aggression_rate

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        profile, _total, _fold_rate, _aggression_rate = self._modeled_profile()
        return self.act_with_profile(state, player, rng, profile)

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        _profile, total, fold_rate, aggression_rate = self._modeled_profile()
        if total == 0:
            return "No opponent actions have been observed yet; the default rule profile was used."
        return (
            f"Across {total} opponent actions, the fold rate is {fold_rate:.0%} and "
            f"the bet/raise rate is {aggression_rate:.0%}; "
            f"{action.kind.value} was selected based on these observations."
        )

    def learning_summary(self) -> dict:
        return {
            opponent: {
                action.value: count for action, count in counts.items()
            }
            for opponent, counts in self.observations.items()
        }

    def persistence_state(self) -> dict:
        return {
            "observations": self.learning_summary(),
            "opponent_key": self.opponent_key,
            "adaptive": self.adaptive,
        }

    def restore_persistence_state(self, data: dict) -> None:
        self.observations = {
            opponent: Counter({ActionKind(action): count for action, count in counts.items()})
            for opponent, counts in data["observations"].items()
        }
        self.opponent_key = data["opponent_key"]
        self.adaptive = data["adaptive"]
