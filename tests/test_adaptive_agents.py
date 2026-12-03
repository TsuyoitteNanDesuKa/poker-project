"""Controlled adaptation and imperfect-information regression tests."""

import copy
import random

import pytest

from poker.agents import create_agent
from poker.agents.bandit import BanditAgent
from poker.agents.equity_agent import EquityAgent
from poker.agents.heuristic import HeuristicAgent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.opponent_model import OpponentModelAgent
from poker.agents.random_agent import RandomAgent
from poker.agents.tuning import bind_tuner
from poker.core.actions import Action, ActionKind
from poker.core.engine import Deal
from poker.core.games import HOLDEM


AGENTS = (
    "random", "heuristic", "tight_passive", "loose_aggressive",
    "opponent_model", "bandit", "equity", "mcts", "ismcts",
)
TUNABLE_AGENTS = tuple(key for key in AGENTS if key != "bandit")


def _fast_agent(key):
    agent = create_agent(key, "holdem")
    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        agent.iterations = 6
    elif isinstance(agent, EquityAgent):
        agent.samples = 8
    return agent


def _parameters(agent):
    if isinstance(agent, HeuristicAgent):
        return {
            "aggression": agent.profile.aggression[1],
            "tightness": agent.profile.call[1],
        }
    if isinstance(agent, EquityAgent):
        return {"bet_threshold": agent.bet_threshold, "raise_margin": agent.raise_margin}
    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        return {"exploration": agent.exploration}
    if isinstance(agent, RandomAgent):
        return {"bet_bias": agent.bet_bias}
    raise AssertionError(f"unexpected tunable agent: {agent.key}")


@pytest.mark.parametrize("key", TUNABLE_AGENTS)
def test_agent_tuner_windows_bounds_and_continued_learning(key):
    agent = _fast_agent(key)
    tuner = bind_tuner(agent)
    assert tuner is not None
    initial = tuner.snapshot()
    initial_parameters = _parameters(agent)

    for _ in range(tuner.window - 1):
        assert tuner.observe(1.0) == []
        assert tuner.snapshot() == initial
        assert _parameters(agent) == initial_parameters
    assert tuner.observe(1.0)
    first = tuner.snapshot()
    assert first != initial
    assert _parameters(agent) == pytest.approx(first)

    # Multiple positive and negative windows exercise boundaries and reversals.
    for index in range(24 * tuner.window):
        tuner.observe(1.0 if (index // tuner.window) % 2 == 0 else -1.0)
        for knob in tuner.knobs.values():
            assert knob.low <= knob.value <= knob.high
        assert _parameters(agent) == pytest.approx(tuner.snapshot())
        if isinstance(agent, HeuristicAgent):
            assert all(0 <= value <= 1 for value in agent.profile.aggression + agent.profile.call)
    assert tuner.hands_observed == 25 * tuner.window
    assert tuner.snapshot() != first


def test_opponent_model_returns_to_prior_profile_and_keeps_learning():
    agent = OpponentModelAgent()
    agent.set_opponent("folding")
    for _ in range(8):
        agent.observe_opponent_action(Action.fold(), "folding")
    folding_profile = agent._modeled_profile()
    agent.set_opponent("aggressive")
    for _ in range(8):
        agent.observe_opponent_action(Action.bet(2), "aggressive")
    aggressive_profile = agent._modeled_profile()
    assert folding_profile[0].aggression[1] > aggressive_profile[0].aggression[1]
    assert aggressive_profile[0].call[1] > folding_profile[0].call[1]

    agent.set_opponent("folding")
    assert agent._modeled_profile() == folding_profile
    agent.observe_opponent_action(Action.fold(), "folding")
    assert agent._modeled_profile()[1] == 9
    assert agent.learning_summary()["aggressive"]["bet"] == 8


def test_bandit_returns_to_previous_opponent_and_continues_updating():
    agent = BanditAgent(exploration=0.0)
    state = HOLDEM.initial_state(random.Random(4), button=0)
    player = state.current_player()
    agent.set_opponent("first")
    for seed in range(3):
        assert agent.act(state, player, random.Random(seed)) in state.legal_actions()
        agent.observe_result(5.0 if agent._selected == "loose_aggressive" else -5.0)
    first = copy.deepcopy(agent.learning_summary()["first"])

    agent.set_opponent("second")
    agent.act(state, player, random.Random(4))
    agent.observe_result(-1.0)
    assert agent.learning_summary()["first"] == first

    agent.set_opponent("first")
    agent.act(state, player, random.Random(5))
    assert agent._selected == "loose_aggressive"
    agent.observe_result(5.0)
    assert sum(arm["hands"] for arm in agent.learning_summary()["first"].values()) == 4
    assert sum(arm["hands"] for arm in agent.learning_summary()["second"].values()) == 1


def _street_states():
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


def _change_hidden_cards(state, player):
    visible = set(state.hole_cards(player) + state.revealed_public_cards)
    remaining = iter(card for card in reversed(state.rules.deck) if card not in visible)
    private = list(state.deal.private)
    for seat in range(state.rules.num_players):
        if seat != player:
            private[seat * 2 : seat * 2 + 2] = [next(remaining), next(remaining)]
    public = state.revealed_public_cards + tuple(
        next(remaining)
        for _ in range(state.rules.public_cards - len(state.revealed_public_cards))
    )
    deal = Deal(tuple(private), public, 2, 4, state.deal.button)
    return state.game.state_from_deal(deal, state.history)


@pytest.mark.parametrize("key", AGENTS)
def test_adapted_agents_ignore_hidden_cards_on_every_street(key):
    agent = _fast_agent(key)
    agent.set_adaptive(True)
    agent.set_opponent("table")
    tuner = bind_tuner(agent)
    if tuner is not None:
        for _ in range(tuner.window):
            tuner.observe(1.0)
    for _ in range(4):
        agent.observe_opponent_action(Action.fold(), "table")
    if isinstance(agent, BanditAgent):
        state = _street_states()[0]
        agent.act(state, state.current_player(), random.Random(1))
        agent.observe_result(1.0)

    for state in _street_states():
        player = state.current_player()
        changed = _change_hidden_cards(state, player)
        assert state.deal != changed.deal
        assert state.hole_cards(player) == changed.hole_cards(player)
        assert state.revealed_public_cards == changed.revealed_public_cards
        assert any(
            state.hole_cards(seat) != changed.hole_cards(seat)
            for seat in range(4) if seat != player
        )
        if state.round_index < 3:
            assert state.deal.public != changed.deal.public
        assert state.information_set(player) == changed.information_set(player)
        assert state.legal_actions() == changed.legal_actions()
        for seed in (2, 19):
            left = copy.deepcopy(agent)
            right = copy.deepcopy(agent)
            action = left.act(state, player, random.Random(seed))
            other_action = right.act(changed, player, random.Random(seed))
            assert action in state.legal_actions()
            assert other_action == action
