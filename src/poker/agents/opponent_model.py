"""Observed-action opponent model layered over the readable heuristic policy."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

from poker.agents.heuristic import HeuristicAgent, HeuristicProfile
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState, replay_history


@dataclass
class OpponentModelAgent(HeuristicAgent):
    key = "opponent_model"
    label_tr = "Opponent Model"
    learns_online = True
    description_tr = (
        "Tracks how each seat folds and plays aggressively, then adjusts "
        "betting and calling thresholds against the latest relevant opponent."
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

    def _opponent_for_state(self, state: LimitPokerState, player: int) -> str:
        round_actions = []
        actors = state.action_actors()
        for index, (actor, action) in enumerate(zip(actors, state.history, strict=True)):
            if (
                actor != player
                and replay_history(
                    state.rules, state.history[:index], state.deal.button
                ).round_index == state.round_index
            ):
                round_actions.append((actor, action))

        aggressors = [
            actor
            for actor, action in round_actions
            if action.kind in (ActionKind.BET, ActionKind.RAISE)
        ]
        if aggressors:
            return f"seat:{aggressors[-1]}"
        if round_actions:
            return f"seat:{round_actions[-1][0]}"
        return self.opponent_key

    def _modeled_profile(
        self, opponent_key: str | None = None
    ) -> tuple[HeuristicProfile, int, float, float]:
        key = opponent_key or self.opponent_key
        counts = self._observations_for(key)[1]
        counts = counts or Counter()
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

    def _observations_for(
        self, opponent_key: str
    ) -> tuple[str, Counter[ActionKind] | None]:
        counts = self.observations.get(opponent_key)
        if counts is None and opponent_key.startswith("seat:"):
            return self.opponent_key, self.observations.get(self.opponent_key)
        return opponent_key, counts

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        opponent_key = self._opponent_for_state(state, player)
        profile, _total, _fold_rate, _aggression_rate = self._modeled_profile(opponent_key)
        return self.act_with_profile(state, player, rng, profile)

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        opponent_key = self._opponent_for_state(state, player)
        source_key, _counts = self._observations_for(opponent_key)
        _profile, total, fold_rate, aggression_rate = self._modeled_profile(opponent_key)
        if total == 0:
            return "No opponent actions have been observed yet; the default rule profile was used."
        source = (
            f"the legacy {source_key} aggregate"
            if source_key != opponent_key else f"{opponent_key}"
        )
        return (
            f"Using {source}, across {total} observed actions, the fold rate is "
            f"{fold_rate:.0%} and "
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
