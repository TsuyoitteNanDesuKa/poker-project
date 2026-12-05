"""Test yardimcilari: agac dolasimi ve dagitim kurma."""

from __future__ import annotations

from collections.abc import Iterator
import random

from poker.agents import create_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import Deal, LimitPoker, LimitPokerState


def _cards_by_rank(game: LimitPoker) -> dict[int, list]:
    grouped: dict[int, list] = {}
    for card in game.rules.deck:
        grouped.setdefault(card.rank, []).append(card)
    return grouped


def _pick(grouped: dict[int, list], rank: int, avoid: set):
    for card in grouped[rank]:
        if card not in avoid:
            avoid.add(card)
            return card
    raise ValueError(f"rank {rank} icin bos kart kalmadi (yardimci dagitim)")


def kuhn_deal(rank0: int, rank1: int) -> Deal:
    """Kuhn icin ranklari verilen dagitimi kurar."""
    from poker.core.games import KUHN

    grouped = _cards_by_rank(KUHN)
    avoid: set = set()
    return Deal(private=(_pick(grouped, rank0, avoid), _pick(grouped, rank1, avoid)))


def leduc_deal(rank0: int, rank1: int, public_rank: int) -> Deal:
    """Leduc icin (ozel, ozel, public) ranklari verilen dagitimi kurar."""
    from poker.core.games import LEDUC

    grouped = _cards_by_rank(LEDUC)
    avoid: set = set()
    first = _pick(grouped, rank0, avoid)
    second = _pick(grouped, rank1, avoid)
    public = _pick(grouped, public_rank, avoid)
    return Deal(private=(first, second), public=(public,))


def iter_tree(state: LimitPokerState) -> Iterator[LimitPokerState]:
    """Bir dagitimdaki tum erisilebilir durumlari (agac) dolasir."""
    yield state
    if state.is_terminal:
        return
    for action in state.legal_actions():
        yield from iter_tree(state.apply(action))


def terminal_states(game: LimitPoker, deal: Deal) -> list[LimitPokerState]:
    return [s for s in iter_tree(game.state_from_deal(deal)) if s.is_terminal]


def history_of(state: LimitPokerState) -> tuple[Action, ...]:
    return state.history


HOLDEM_AGENTS = (
    "random", "heuristic", "tight_passive", "loose_aggressive",
    "opponent_model", "bandit", "contextual_bandit", "equity", "mcts", "ismcts",
)


def fast_holdem_agent(key):
    agent = create_agent(key, "holdem")
    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        agent.iterations = 6
    elif isinstance(agent, EquityAgent):
        agent.samples = 8
    return agent


def holdem_street_states():
    from poker.core.games import HOLDEM

    state = HOLDEM.initial_state(random.Random(37), button=0)
    states = []
    for street in range(4):
        assert state.round_index == street
        states.append(state)
        while not state.is_terminal and state.round_index == street:
            action = next(
                action for action in state.legal_actions()
                if action.kind in (ActionKind.CHECK, ActionKind.CALL)
            )
            state = state.apply(action)
    return states
