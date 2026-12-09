"""Non-adaptive, test-only Hold'em opponent policies."""

from __future__ import annotations

import random

from poker.agents.base import BaseAgent
from poker.agents.heuristic import HeuristicAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState

STRATEGY_KEYS = (
    "fixed_bluffer",
    "fixed_calling_station",
    "fixed_nit",
    "fixed_tag",
    "fixed_lag",
    "fixed_loose_passive",
    "fixed_random",
)


class FixedStrategyAgent(BaseAgent):
    """A fixed policy used only in controlled Hold'em experiments."""

    def __init__(self, strategy: str) -> None:
        if strategy not in STRATEGY_KEYS:
            raise ValueError(f"unknown fixed strategy: {strategy}")
        self.key = strategy
        self.label_tr = strategy.replace("fixed_", "").replace("_", " ").title()
        self.description_tr = f"Non-adaptive test policy: {self.label_tr}."
        self.strategy = strategy
        self._strength = HeuristicAgent()

    def set_adaptive(self, enabled: bool) -> None:
        if enabled:
            raise ValueError("fixed strategy opponents cannot be adaptive")

    def _legal_by_kind(
        self, state: LimitPokerState
    ) -> tuple[list[Action], list[Action], list[Action], list[Action], list[Action]]:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal state has no legal action")
        return tuple(
            [action for action in legal if action.kind is kind]
            for kind in (
                ActionKind.FOLD,
                ActionKind.CHECK,
                ActionKind.CALL,
                ActionKind.BET,
                ActionKind.RAISE,
            )
        )

    def _strength_bucket(self, state: LimitPokerState, player: int) -> int:
        strength, _ = self._strength.hand_strength(state, player)
        return self._strength._bucket(strength)

    @staticmethod
    def _fallback(legal: list[Action]) -> Action:
        for kind in (ActionKind.CHECK, ActionKind.CALL, ActionKind.FOLD):
            action = next((item for item in legal if item.kind is kind), None)
            if action is not None:
                return action
        return legal[0]

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        fold, check, call, bet, raise_ = self._legal_by_kind(state)
        legal = state.legal_actions()
        aggressive = bet + raise_

        if self.strategy == "fixed_bluffer":
            if aggressive:
                return aggressive[-1]
            return self._fallback(list(legal))

        if self.strategy == "fixed_calling_station":
            if call:
                return call[0]
            if check:
                return check[0]
            return self._fallback(list(legal))

        if self.strategy == "fixed_random":
            return legal[rng.randrange(len(legal))]

        bucket = self._strength_bucket(state, player)
        if self.strategy == "fixed_nit":
            if bucket == 0:
                return fold[0] if fold else (check[0] if check else self._fallback(list(legal)))
            if bucket == 1:
                if call and fold:
                    return fold[0]
                return check[0] if check else self._fallback(list(legal))
            if aggressive:
                return aggressive[-1]
            return (
                call[0]
                if call
                else (check[0] if check else self._fallback(list(legal)))
            )

        if self.strategy == "fixed_tag":
            if bucket == 0:
                return fold[0] if fold else (check[0] if check else self._fallback(list(legal)))
            if bucket == 1:
                if call:
                    return call[0]
                return check[0] if check else self._fallback(list(legal))
            if aggressive:
                return aggressive[-1]
            return (
                call[0]
                if call
                else (check[0] if check else self._fallback(list(legal)))
            )

        if self.strategy == "fixed_lag":
            aggression = (0.45, 0.70, 0.95)[bucket]
            calling = (0.40, 0.72, 0.90)[bucket]
        elif self.strategy == "fixed_loose_passive":
            aggression = (0.02, 0.08, 0.20)[bucket]
            calling = (0.85, 0.92, 0.98)[bucket]
        else:
            raise RuntimeError(f"unhandled fixed strategy: {self.strategy}")

        if aggressive and rng.random() < aggression:
            return aggressive[-1]
        if call and rng.random() < calling:
            return call[0]
        if check:
            return check[0]
        if fold:
            return fold[0]
        return self._fallback(list(legal))

    def persistence_state(self) -> dict:
        return {"strategy": self.strategy}

    def restore_persistence_state(self, data: dict) -> None:
        if data and data != {"strategy": self.strategy}:
            raise ValueError("persisted fixed strategy does not match this policy")
