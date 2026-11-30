"""Information-set MCTS with shared statistics for indistinguishable states."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from poker.agents.base import BaseAgent
from poker.core.actions import Action
from poker.core.engine import LimitPokerState


@dataclass
class _InfoNode:
    visits: int = 0
    children: dict[Action, "_Edge"] | None = None


@dataclass
class _Edge:
    visits: int = 0
    total: float = 0.0


@dataclass
class InformationSetMCTSAgent(BaseAgent):
    key = "ismcts"
    label_tr = "IS-MCTS (Bilgi Kümesi Araması)"
    description_tr = (
        "Aynı bilgi kümesine düşen gizli kart dağılımlarının arama istatistiklerini "
        "paylaşarak determinize MCTS'in strategy fusion riskini azaltır."
    )
    iterations: int = 400
    exploration: float = 1.4

    def __post_init__(self) -> None:
        if self.iterations < 1:
            raise ValueError("iterations pozitif olmali")
        if self.exploration < 0:
            raise ValueError("exploration negatif olamaz")

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        if len(legal) == 1:
            return legal[0]

        game = state.game
        if game.enumerable:
            worlds = game.consistent_deals(state, player)
            if not worlds:
                raise RuntimeError("bilgi kumesiyle tutarli dagitim bulunamadi")

            def sample_deal():
                return worlds[rng.randrange(len(worlds))]
        else:

            def sample_deal():
                return game.sample_consistent_deal(state, player, rng)

        nodes: dict[str, _InfoNode] = {}
        root_key = state.information_set(player)
        for _ in range(self.iterations):
            deal = sample_deal()
            determinization = game.state_from_deal(deal, state.history)
            self._simulate(nodes, determinization, player, rng)

        root = nodes[root_key]
        if not root.children:
            raise RuntimeError("IS-MCTS kok dugumunde aksiyon istatistigi olusmadi")
        return max(root.children.items(), key=lambda item: item[1].visits)[0]

    def _simulate(
        self,
        nodes: dict[str, _InfoNode],
        state: LimitPokerState,
        player: int,
        rng: random.Random,
    ) -> float:
        if state.is_terminal:
            return state.returns()[player]

        key = state.information_set(state.current_player())
        node = nodes.setdefault(key, _InfoNode())
        legal = state.legal_actions()
        if node.children is None:
            node.children = {action: _Edge() for action in legal}
            action = legal[rng.randrange(len(legal))]
            value = self._rollout(state.apply(action), player, rng)
            edge = node.children[action]
            edge.visits += 1
            edge.total += value
            node.visits += 1
            return value

        action = self._select(node, state.current_player() == player, rng)
        edge = node.children[action]
        next_state = state.apply(action)
        value = (
            self._rollout(next_state, player, rng)
            if edge.visits == 0
            else self._simulate(nodes, next_state, player, rng)
        )
        edge.visits += 1
        edge.total += value
        node.visits += 1
        return value

    def _select(self, node: _InfoNode, maximizing: bool, rng: random.Random) -> Action:
        assert node.children is not None
        unvisited = [action for action, edge in node.children.items() if edge.visits == 0]
        if unvisited:
            return unvisited[rng.randrange(len(unvisited))]

        log_visits = math.log(max(node.visits, 1))
        best_score = float("-inf")
        best_actions: list[Action] = []
        for action, edge in node.children.items():
            mean = edge.total / edge.visits
            exploit = mean if maximizing else -mean
            score = exploit + self.exploration * math.sqrt(log_visits / edge.visits)
            if score > best_score:
                best_score = score
                best_actions = [action]
            elif score == best_score:
                best_actions.append(action)
        return best_actions[rng.randrange(len(best_actions))]

    def _rollout(self, state: LimitPokerState, player: int, rng: random.Random) -> float:
        while not state.is_terminal:
            legal = state.legal_actions()
            state = state.apply(legal[rng.randrange(len(legal))])
        return state.returns()[player]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        return (
            f"{self.iterations} IS-MCTS simulasyonunda gorunemeyen kartlar "
            "tutarlilikla orneklendi; ayni bilgi kumesindeki arama istatistikleri "
            "paylasildi."
        )
