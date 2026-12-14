"""MCTS ajan (determinizasyonlu UCT).

Eksik bilgiyle basa cikmak icin her simulasyonda, oyuncunun gozlemiyle
tutarli rastgele bir "dunya" (dagitim) orneklenir; agac bu dunya uzerinde
UCT ile buyutulur. Bu yaklasim literaturde *determinized MCTS* olarak bilinir.

Not: Paylasilan agac, farkli dunyalardan gelen degerleri ortalar
(strategy fusion riski). Bu bilincli bir sadelestirmedir; ogretici amacla
``explain`` ciktisinda belirtilir.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from time import perf_counter
from typing import Literal

from poker.agents.base import BaseAgent
from poker.agents.heuristic import HeuristicAgent
from poker.core.actions import Action
from poker.core.engine import LimitPokerState

EXPLORATION = 1.4


class _Node:
    __slots__ = ("visits", "total", "children")

    def __init__(self, player_count: int) -> None:
        self.visits = 0
        self.total = [0.0] * player_count
        self.children: dict[Action, "_Node"] = {}


@dataclass
class MCTSAgent(BaseAgent):
    key = "mcts"
    label_tr = "MCTS (Monte Carlo Tree Search)"
    description_tr = (
        "Samples hidden cards in each simulation and uses UCT to explore promising "
        "moves more often while respecting imperfect information."
    )
    iterations: int = 400
    exploration: float = EXPLORATION
    rollout_policy: Literal["random", "heuristic"] = "random"
    selection_policy: Literal["coalition", "max_n"] = "coalition"
    time_budget_ms: float | None = None
    timed_iterations: int = field(default=0, init=False)
    timed_decisions: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if self.rollout_policy not in ("random", "heuristic"):
            raise ValueError(f"Unknown MCTS rollout policy: {self.rollout_policy}")
        if self.selection_policy not in ("coalition", "max_n"):
            raise ValueError(f"Unknown MCTS selection policy: {self.selection_policy}")
        if self.time_budget_ms is not None and (
            isinstance(self.time_budget_ms, bool)
            or not isinstance(self.time_budget_ms, (int, float))
            or not math.isfinite(self.time_budget_ms)
            or self.time_budget_ms <= 0
        ):
            raise ValueError("MCTS time budget must be a positive finite number of milliseconds")

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        if len(legal) == 1:
            return legal[0]

        game = state.game
        if game.enumerable:
            worlds = game.consistent_deals(state, player)

            def sample_deal() -> object:
                return worlds[rng.randrange(len(worlds))]

            if not worlds:  # pragma: no cover - savunma amacli
                return legal[rng.randrange(len(legal))]
        else:
            # 52 kartli oyunlarda numaralandirma imkansiz: her simulasyonda
            # gozleme uygun tek bir dunya orneklenir.
            def sample_deal() -> object:
                return game.sample_consistent_deal(state, player, rng)

        root = _Node(state.rules.num_players)
        deadline = (
            perf_counter() + self.time_budget_ms / 1000
            if self.time_budget_ms is not None else None
        )
        completed = 0
        while (
            completed < self.iterations if deadline is None
            else completed == 0 or perf_counter() < deadline
        ):
            deal = sample_deal()
            det = game.state_from_deal(deal, state.history)
            value = self._simulate(root, det, player, rng)
            root.visits += 1
            for index, utility in enumerate(value):
                root.total[index] += utility
            completed += 1

        if deadline is not None:
            self.timed_iterations += completed
            self.timed_decisions += 1

        if not root.children:  # pragma: no cover - savunma amacli
            return legal[0]
        return max(root.children.items(), key=lambda item: item[1].visits)[0]

    # -- yardimcilar ----------------------------------------------------
    def _simulate(
        self, node: _Node, state: LimitPokerState, player: int, rng: random.Random
    ) -> tuple[float, ...]:
        """Return each player's utility for one simulation.

        Istatistik guncellemesi **cagiran tarafta, cocuk dugume** yapilir:
        her ziyaret cocugun ``visits``/``total`` degerini artirir. (Onceki
        surumde cocuklar hic guncellenmiyordu; secim hep ilk aksiyona dusuyordu.)
        Kok dugumun sayaci ``act`` icinde tutulur.
        """
        if state.is_terminal:
            return state.returns()

        legal = state.legal_actions()
        if not node.children:
            for action in legal:
                node.children[action] = _Node(state.rules.num_players)
            action = legal[rng.randrange(len(legal))]
        else:
            action = self._select(node, state.current_player(), player, rng)

        child = node.children[action]
        next_state = state.apply(action)
        if child.visits == 0:
            value = self._rollout(next_state, rng)
        else:
            value = self._simulate(child, next_state, player, rng)

        child.visits += 1
        for index, utility in enumerate(value):
            child.total[index] += utility
        return value

    def _select(
        self, node: _Node, acting_player: int, root_player: int, rng: random.Random
    ) -> Action:
        """Select by own utility (max-n) or treat opponents as a coalition."""
        unvisited = [a for a, child in node.children.items() if child.visits == 0]
        if unvisited:
            return unvisited[rng.randrange(len(unvisited))]

        log_n = math.log(max(node.visits, 1))
        best_action: Action | None = None
        best_score = float("-inf")
        for action, child in node.children.items():
            if self.selection_policy == "max_n":
                exploit = child.total[acting_player] / child.visits
            else:
                root_value = child.total[root_player] / child.visits
                exploit = root_value if acting_player == root_player else -root_value
            bonus = self.exploration * math.sqrt(log_n / child.visits)
            score = exploit + bonus
            if score > best_score:
                best_score = score
                best_action = action
        assert best_action is not None
        return best_action

    def _rollout(self, state: LimitPokerState, rng: random.Random) -> tuple[float, ...]:
        heuristic = HeuristicAgent() if self.rollout_policy == "heuristic" else None
        while not state.is_terminal:
            if heuristic is None:
                legal = state.legal_actions()
                action = legal[rng.randrange(len(legal))]
            else:
                action = heuristic.act(state, state.current_player(), rng)
            state = state.apply(action)
        return state.returns()

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        if self.time_budget_ms is not None:
            return (
                f"Used a {self.time_budget_ms:g} ms search budget, sampling hidden cards "
                f"with {self.selection_policy} selection from deals consistent with "
                f"the observation and evaluating "
                f"{self.rollout_policy} rollouts."
            )
        return (
            f"Ran {self.iterations} simulations with {self.selection_policy} selection, "
            f"sampling hidden cards from deals consistent with the observation and "
            f"evaluating {self.rollout_policy} rollouts."
        )
