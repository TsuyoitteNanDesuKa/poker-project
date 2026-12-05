"""El oynatma ve ajan karsilastirma kosucusu.

Adalet icin koltuklar eller arasinda degistirilir (seat swapping). Boylece
"ilk oynayan olmanin avantaji" olcumu bozmaz.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from poker.agents.base import BaseAgent
from poker.agents.opponent_model import OpponentModelAgent
from poker.core.actions import Action
from poker.core.engine import Deal, LimitPoker, LimitPokerState
from poker.match.metrics import confidence_interval_95


class IllegalAgentAction(Exception):
    """Ajan yasal olmayan bir aksiyon dondurdu (ajan hatasi)."""


@dataclass(frozen=True)
class HandRecord:
    variant: str
    returns: tuple[float, ...]
    actions: tuple[dict, ...]
    pot: int
    showdown: bool
    winner: int | None
    winners: tuple[int, ...]

    def as_dict(self) -> dict:
        return {
            "variant": self.variant,
            "returns": list(self.returns),
            "actions": list(self.actions),
            "pot": self.pot,
            "showdown": self.showdown,
            "winner": self.winner,
        }


def play_hand(
    game: LimitPoker,
    agents: tuple[BaseAgent, ...],
    rng: random.Random,
    button: int | None = None,
    *,
    deal: Deal | None = None,
    agent_rngs: Sequence[random.Random] | None = None,
    decision_times: list[list[float]] | None = None,
    decision_observer: Callable[[LimitPokerState, int, random.Random], None] | None = None,
) -> tuple[LimitPokerState, HandRecord]:
    """Bir eli oynatir; ajan ciktisinin yasal oldugunu dogrular."""
    if len(agents) != game.num_players:
        raise ValueError(f"{game.num_players} oyuncu icin ayni sayida ajan gerekli")
    if deal is not None and button is not None:
        raise ValueError("button is specified by the supplied deal")
    if deal is not None and (
        len(deal.public) != game.rules.public_cards
        or not set(deal.private + deal.public).issubset(game.rules.deck)
    ):
        raise ValueError("deal does not match the game deck or public card count")
    if agent_rngs is not None and len(agent_rngs) != game.num_players:
        raise ValueError("one random generator is required per player")
    if decision_times is not None and len(decision_times) != game.num_players:
        raise ValueError("one timing list is required per player")
    for seat, agent in enumerate(agents):
        if game.num_players == 2:
            agent.set_opponent(agents[1 - seat].key)
        else:
            agent.set_opponent("table")
    state = game.state_from_deal(deal) if deal is not None else game.initial_state(rng, button=button)
    log: list[dict] = []

    guard = 0
    while not state.is_terminal:
        guard += 1
        if guard > 200:  # pragma: no cover - sonsuz dongu korumasi
            raise RuntimeError("el makul adimda bitmedi; motor hatasi olabilir")
        player = state.current_player()
        action_rng = agent_rngs[player] if agent_rngs is not None else rng
        if decision_observer is not None:
            decision_observer(state, player, action_rng)
        if decision_times is None:
            action = agents[player].act(state, player, action_rng)
        else:
            start = time.perf_counter()
            action = agents[player].act(state, player, action_rng)
            decision_times[player].append(time.perf_counter() - start)
        legal = state.legal_actions()
        if action not in legal:
            raise IllegalAgentAction(
                f"{agents[player].key} yasal olmayan aksiyon dondurdu: {action}. "
                f"Yasal: {[str(a) for a in legal]}"
            )
        for seat, agent in enumerate(agents):
            if seat != player:
                if isinstance(agent, OpponentModelAgent):
                    opponent_key = f"seat:{player}"
                else:
                    opponent_key = agents[player].key if game.num_players == 2 else "table"
                agent.observe_opponent_action(action, opponent_key)
        log.append(
            {
                "player": player,
                "agent": agents[player].key,
                "action": action.code,
                "label": action.label_tr,
            }
        )
        state = state.apply(action)

    returns = state.returns()
    for seat, agent in enumerate(agents):
        agent.observe_result(returns[seat])

    showdown = len(set(range(game.num_players)) - set(state.progress.folded_players)) > 1
    winners = state.showdown_winners() if showdown else tuple(
        seat
        for seat in range(game.num_players)
        if seat not in state.progress.folded_players
    )
    return state, HandRecord(
        variant=game.rules.name,
        returns=state.returns(),
        actions=tuple(log),
        pot=state.pot,
        showdown=showdown,
        winner=winners[0] if len(winners) == 1 else None,
        winners=winners,
    )


@dataclass
class MatchReport:
    """Cok elli karsilastirma raporu.

    Sonuclar **koltuk rolu** ("a"/"b") ile anahtarlanir; boylece iki koltukta
    da ayni ajan tipi oynasa bile olcumler birbirine karismaz.
    """

    variant: str
    hands: int
    keys: tuple[str, str]
    labels: tuple[str, str]
    ev: dict[str, float] = field(default_factory=lambda: {"a": 0.0, "b": 0.0})
    wins: dict[str, int] = field(default_factory=lambda: {"a": 0, "b": 0})
    losses: dict[str, int] = field(default_factory=lambda: {"a": 0, "b": 0})
    pushes: dict[str, int] = field(default_factory=lambda: {"a": 0, "b": 0})
    ev_series: dict[str, list[float]] = field(default_factory=lambda: {"a": [], "b": []})
    avg_pot: float = 0.0
    elapsed_ms: float = 0.0
    samples: list[HandRecord] = field(default_factory=list)

    @property
    def ev_per_hand(self) -> dict[str, float]:
        return {role: (self.ev[role] / self.hands if self.hands else 0.0) for role in ("a", "b")}

    def confidence(self) -> dict[str, tuple[float, float]]:
        return {role: confidence_interval_95(self.ev_series[role]) for role in ("a", "b")}

    def _player(self, role: str, index: int) -> dict:
        ci = self.confidence()[role]
        return {
            "key": self.keys[index],
            "label": self.labels[index],
            "net": round(self.ev[role], 2),
            "ev_per_hand": round(self.ev_per_hand[role], 4),
            "ci95_per_hand": [round(x, 4) for x in ci],
            "wins": self.wins[role],
            "losses": self.losses[role],
            "pushes": self.pushes[role],
        }

    def as_dict(self, include_samples: bool = True) -> dict:
        ci_a = self.confidence()["a"]
        return {
            "variant": self.variant,
            "hands": self.hands,
            "player_a": self._player("a", 0),
            "player_b": self._player("b", 1),
            "avg_pot": round(self.avg_pot, 2),
            "elapsed_ms": round(self.elapsed_ms, 1),
            "significant": not (ci_a[0] <= 0.0 <= ci_a[1]),
            "samples": [s.as_dict() for s in self.samples] if include_samples else [],
        }


def play_match(
    game: LimitPoker,
    agent_a: BaseAgent,
    agent_b: BaseAgent,
    hands: int = 200,
    seed: int = 42,
    swap_seats: bool = True,
    keep_samples: int = 3,
    extra_agents: tuple[BaseAgent, ...] | None = None,
    adaptive: bool = False,
) -> MatchReport:
    """Iki ajan arasinda cok elli bir karsilasma oynatir ve olcumleri toplar."""
    if hands <= 0:
        raise ValueError("hands pozitif olmali")
    rng = random.Random(seed)

    report = MatchReport(
        variant=game.rules.name,
        hands=hands,
        keys=(agent_a.key, agent_b.key),
        labels=(agent_a.label_tr, agent_b.label_tr),
    )

    total_pot = 0
    samples: list[HandRecord] = []
    started = time.perf_counter()

    if extra_agents is None:
        if game.num_players == 2:
            extra_agents = ()
        else:
            from poker.agents.random_agent import RandomAgent

            extra_agents = tuple(RandomAgent() for _ in range(game.num_players - 2))
    if len(extra_agents) != game.num_players - 2:
        raise ValueError(f"{game.num_players - 2} ek ajan gerekli")

    tuners = {}
    if adaptive:
        from poker.agents.tuning import bind_tuner

        for agent in (agent_a, agent_b, *extra_agents):
            agent.set_adaptive(True)
            tuner = bind_tuner(agent)
            if tuner is not None:
                tuners[id(agent)] = tuner

    for index in range(hands):
        swap = swap_seats and index % 2 == 1
        lead_agents = (agent_b, agent_a) if swap else (agent_a, agent_b)
        agents = (*lead_agents, *extra_agents)
        roles = ("b", "a") if swap else ("a", "b")

        button = index % game.num_players if game.rules.blinds is not None else None
        state, record = play_hand(game, agents, rng, button=button)
        if adaptive:
            for seat, agent in enumerate(agents):
                tuner = tuners.get(id(agent))
                if tuner is not None:
                    tuner.observe(record.returns[seat])
        total_pot += record.pot

        for seat in range(2):
            role = roles[seat]
            value = record.returns[seat]
            report.ev[role] += value
            report.ev_series[role].append(value)
            if value > 0:
                report.wins[role] += 1
            elif value < 0:
                report.losses[role] += 1
            else:
                report.pushes[role] += 1

        if len(samples) < keep_samples:
            samples.append(record)

    report.elapsed_ms = (time.perf_counter() - started) * 1000
    report.avg_pot = total_pot / hands
    report.samples = samples
    return report
