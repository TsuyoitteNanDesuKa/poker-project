"""CFR (Counterfactual Regret Minimization) ajan.

CFR, eksik bilgi oyunlarinda dengesel (Nash) stratejiye yakinsayan bir
algoritmadir. Kuhn ve Leduc gibi kucuk oyunlarda birkac bin iterasyonda
kullanilabilir bir strateji uretir. Bu ajan projedeki **"optimal referans"**
rolunu ustlenir: diger ajanlarin basarisini buna gore olceriz.

Uygulama: sans orneklemeli (chance-sampled) CFR. Her iterasyonda bir dagitim
orneklenir ve o dagitim uzerinde tum agac dolasilir.

Denge kontrolu icin bilinen Kuhn gercekleri test edilir:
  * Oyuncu 0, K ile her zaman bahis yapar.
  * Oyuncu 0, J ile asla bahis yapmaz.
  * Oyuncu 1, J ile bahse asla gormez (fold).
"""

from __future__ import annotations

import random
import threading
from dataclasses import dataclass, field

from poker.agents.base import BaseAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPoker, LimitPokerState


@dataclass
class CFRAgent(BaseAgent):
    key = "cfr"
    label_tr = "CFR (Equilibrium Strategy)"
    description_tr = (
        "Uses a strategy trained with Counterfactual Regret Minimization to "
        "approximate equilibrium. Serves as the project's optimal reference agent."
    )
    iterations: int = 6000
    seed: int = 7
    game: LimitPoker | None = None

    _regret: dict[str, dict[Action, float]] = field(default_factory=dict, init=False, repr=False)
    _strategy_sum: dict[str, dict[Action, float]] = field(
        default_factory=dict, init=False, repr=False
    )
    _trained: bool = field(default=False, init=False, repr=False)
    _iteration: int = field(default=0, init=False, repr=False)

    # -- egitim ---------------------------------------------------------
    def train(self, game: LimitPoker | None = None, iterations: int | None = None) -> None:
        if game is not None:
            self.game = game
        if self.game is None:
            raise ValueError("CFR egitimi icin bir oyun (game) gerekli")
        rounds = iterations if iterations is not None else self.iterations
        rng = random.Random(self.seed)
        deals = self.game.enumerate_deals()

        for t in range(1, rounds + 1):
            self._iteration = t
            deal = deals[rng.randrange(len(deals))]
            self._cfr(self.game.state_from_deal(deal), 1.0, 1.0)
        self._trained = True

    def _regret_matching(self, key: str, actions: tuple[Action, ...]) -> dict[Action, float]:
        regrets = self._regret.get(key, {})
        positive = {a: max(0.0, regrets.get(a, 0.0)) for a in actions}
        total = sum(positive.values())
        if total > 0.0:
            return {a: p / total for a, p in positive.items()}
        uniform = 1.0 / len(actions)
        return {a: uniform for a in actions}

    def _cfr(self, state: LimitPokerState, reach0: float, reach1: float) -> float:
        """Player 0'in beklenen faydasini dondurur."""
        if state.is_terminal:
            return state.returns()[0]

        player = state.current_player()
        key = state.information_set(player)
        actions = state.legal_actions()
        strategy = self._regret_matching(key, actions)

        # CFR+ : strateji ortalamasinda iterasyon sayisiyla dogrusal agirlik.
        own_reach = (reach0 if player == 0 else reach1) * self._iteration
        bucket = self._strategy_sum.setdefault(key, {})
        for action in actions:
            bucket[action] = bucket.get(action, 0.0) + own_reach * strategy[action]

        action_utils = [0.0] * len(actions)
        node_util = 0.0
        for index, action in enumerate(actions):
            next_state = state.apply(action)
            if player == 0:
                util = self._cfr(next_state, reach0 * strategy[action], reach1)
            else:
                util = self._cfr(next_state, reach0, reach1 * strategy[action])
            action_utils[index] = util
            node_util += strategy[action] * util

        counterfactual_reach = reach1 if player == 0 else reach0
        sign = 1.0 if player == 0 else -1.0
        regrets = self._regret.setdefault(key, {})
        for index, action in enumerate(actions):
            delta = sign * (action_utils[index] - node_util)
            # CFR+ : negatif kumulatif pismanlik sifira kilitlenir.
            regrets[action] = max(0.0, regrets.get(action, 0.0) + counterfactual_reach * delta)
        return node_util

    # -- oynama ---------------------------------------------------------
    def _ensure_trained(self, state: LimitPokerState) -> None:
        if not self._trained:
            self.train(state.game)

    def average_strategy(self, key: str, actions: tuple[Action, ...]) -> dict[Action, float]:
        bucket = self._strategy_sum.get(key, {})
        total = sum(bucket.get(a, 0.0) for a in actions)
        if total > 0.0:
            return {a: bucket.get(a, 0.0) / total for a in actions}
        uniform = 1.0 / len(actions)
        return {a: uniform for a in actions}

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        self._ensure_trained(state)
        strategy = self.average_strategy(state.information_set(player), legal)
        threshold = rng.random()
        cumulative = 0.0
        for action in legal:
            cumulative += strategy[action]
            if threshold <= cumulative:
                return action
        return legal[-1]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        legal = state.legal_actions()
        self._ensure_trained(state)
        strategy = self.average_strategy(state.information_set(player), legal)
        detail = ", ".join(f"{a.label_tr}: {strategy[a]:.0%}" for a in legal)
        return (
            "The CFR equilibrium strategy recommends these probabilities in this "
            f"information set: {detail}. The move was sampled from this distribution."
        )

    def policy(self, state: LimitPokerState, player: int) -> dict[Action, float]:
        """Araclar/testler icin deterministik politika gorunumu."""
        self._ensure_trained(state)
        return self.average_strategy(state.information_set(player), state.legal_actions())


@dataclass
class EpsilonNashAgent(BaseAgent):
    """CFR stratejisinin kontrollu ve ölçülebilir biçimde gürültülü sürümü."""

    key = "epsilon_nash"
    label_tr = "Epsilon-Nash Mixture"
    description_tr = (
        "Mixes the CFR policy with a small uniform action probability to demonstrate "
        "a controlled deviation from equilibrium."
    )
    cfr: CFRAgent
    epsilon: float = 0.05

    def __post_init__(self) -> None:
        if not 0.0 <= self.epsilon <= 1.0:
            raise ValueError("epsilon 0..1 araliginda olmali")

    def policy(self, state: LimitPokerState, player: int) -> dict[Action, float]:
        strategy = self.cfr.policy(state, player)
        uniform = self.epsilon / len(strategy)
        return {
            action: (1.0 - self.epsilon) * probability + uniform
            for action, probability in strategy.items()
        }

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        strategy = self.policy(state, player)
        threshold = rng.random()
        cumulative = 0.0
        for action, probability in strategy.items():
            cumulative += probability
            if threshold <= cumulative:
                return action
        return next(reversed(strategy))

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        distribution = self.policy(state, player)
        detail = ", ".join(
            f"{candidate.label_tr}: {probability:.0%}"
            for candidate, probability in distribution.items()
        )
        return (
            f"Added {self.epsilon:.0%} uniform noise to the CFR distribution: {detail}. "
            "The move was sampled from this mixture."
        )


_TRAINED_CACHE: dict[tuple[str, int, int], CFRAgent] = {}
_CACHE_LOCK = threading.Lock()


def get_cfr_agent(game: LimitPoker, iterations: int = 6000, seed: int = 7) -> CFRAgent:
    """Egitilmis CFR ajanini onbellekten dondurur (tekrar egitimi onler).

    Kilitle korunur: web sunucusu egitimi arka planda isitirken istekler
    ayni ajan ornegini guvenle paylasabilir.
    """
    key = (game.rules.name, iterations, seed)
    with _CACHE_LOCK:
        agent = _TRAINED_CACHE.get(key)
        if agent is None:
            agent = CFRAgent(iterations=iterations, seed=seed, game=game)
            agent.train()
            _TRAINED_CACHE[key] = agent
        return agent


def warm_up(games: list[LimitPoker] | None = None) -> None:
    """CFR stratejilerini onceden egitir (API acilisinda arka planda cagrilir)."""
    from poker.core.games import GAMES

    targets = games if games is not None else [GAMES["kuhn"], GAMES["leduc"]]
    for game in targets:
        iterations = 3000 if game.rules.name == "leduc" else 6000
        get_cfr_agent(game, iterations=iterations)
