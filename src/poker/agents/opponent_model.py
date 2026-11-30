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
    label_tr = "Rakip Modelleyen"
    learns_online = True
    description_tr = (
        "Rakibin fold ve agresif aksiyon sıklıklarını izler; zayıf ve güçlü "
        "eğilimlere göre bahis/call eşiklerini ayarlar."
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
            return "Rakip için henüz gözlem yok; başlangıç kural profili kullanıldı."
        return (
            f"{total} rakip aksiyonunda fold oranı %{fold_rate:.0%}, "
            f"bet/raise oranı %{aggression_rate:.0%}; "
            f"{action.kind.value} bu gözlemlere göre seçildi."
        )

    def learning_summary(self) -> dict:
        return {
            opponent: {
                action.value: count for action, count in counts.items()
            }
            for opponent, counts in self.observations.items()
        }
