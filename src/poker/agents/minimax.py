"""Minimax ajan (alfa-beta budamali) - mukemmel bilgi olcutu.

ONEMLI: Poker eksik bilgi oyunudur. Bu ajan, rakibin elini de "gorur" ve
dolayisiyla gercekci bir rakip degildir. Amaci iki yonlu:

1. Ogretim: "Rakibin kartini bilseydin en iyi hamle ne olurdu?"
2. Olcum: Diger ajanlarin ulasabilecegi teorik ust siniri (upper bound)
   gostermek. Bir ajan minimax'i gecemez; yaklasimi kalitesini olcer.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from poker.agents.base import BaseAgent
from poker.core.actions import Action
from poker.core.engine import LimitPokerState

NEG_INF = float("-inf")
POS_INF = float("inf")


@dataclass
class MinimaxAgent(BaseAgent):
    key = "minimax"
    label_tr = "Minimax (Perfect Information)"
    description_tr = (
        "Alpha-beta minimax. It also sees the opponent's cards, so it is unfair "
        "and only measures a theoretical upper bound."
    )

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        scores = [(self._value(state.apply(a), player, NEG_INF, POS_INF), a) for a in legal]
        best_value = max(value for value, _ in scores)
        best_actions = [action for value, action in scores if value == best_value]
        return best_actions[rng.randrange(len(best_actions))]

    def _value(self, state: LimitPokerState, me: int, alpha: float, beta: float) -> float:
        if state.is_terminal:
            return state.returns()[me]
        actor = state.current_player()
        actions = state.legal_actions()
        if actor == me:
            value = NEG_INF
            for action in actions:
                value = max(value, self._value(state.apply(action), me, alpha, beta))
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = POS_INF
        for action in actions:
            value = min(value, self._value(state.apply(action), me, alpha, beta))
            beta = min(beta, value)
            if beta <= alpha:
                break
        return value

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        value = self._value(state.apply(action), player, NEG_INF, POS_INF)
        return (
            "Minimax estimates the value of this move as "
            f"{value:+.1f} chips, assuming the opponent's hand is known."
        )
