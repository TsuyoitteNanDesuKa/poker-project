"""Controlled adaptation and imperfect-information regression tests."""

import copy
import random

import pytest

from poker.agents.bandit import BanditAgent, ContextualBanditAgent, _Arm
from poker.agents.equity_agent import EquityAgent
from poker.agents.heuristic import HeuristicAgent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.opponent_model import OpponentModelAgent
from poker.agents.random_agent import RandomAgent
from poker.agents.tuning import bind_tuner
from poker.core.actions import Action
from poker.core.engine import Deal
from poker.core.games import HOLDEM
from tests.helpers import HOLDEM_AGENTS, fast_holdem_agent, holdem_street_states


TUNABLE_AGENTS = tuple(
    key for key in HOLDEM_AGENTS if key not in {"bandit", "contextual_bandit"}
)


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
    agent = fast_holdem_agent(key)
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


def test_opponent_model_selects_seat_of_latest_aggressor_and_persists_profiles():
    agent = OpponentModelAgent()
    agent.set_opponent("table")
    for _ in range(10):
        agent.observe_opponent_action(Action.fold(), "seat:2")
        agent.observe_opponent_action(Action.bet(2), "seat:3")
        agent.observe_opponent_action(Action.fold(), "table")
        agent.observe_opponent_action(Action.bet(2), "table")

    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(next(a for a in state.legal_actions() if a.kind.value == "raise"))
    assert state.current_player() == 3
    state = state.apply(next(a for a in state.legal_actions() if a.kind.value == "call"))
    assert state.current_player() == 0
    assert agent._opponent_for_state(state, 0) == "seat:2"

    fold_profile = agent._modeled_profile("seat:2")[0]
    aggressive_profile = agent._modeled_profile("seat:3")[0]
    pooled_profile = agent._modeled_profile("table")[0]
    assert fold_profile.aggression[1] > pooled_profile.aggression[1]
    assert aggressive_profile.call[1] > pooled_profile.call[1]
    assert agent._modeled_profile("seat:2")[1] == 10
    assert agent._modeled_profile("seat:3")[1] == 10

    raised_state = HOLDEM.initial_state(random.Random(1), button=0)
    for _ in range(2):
        raised_state = raised_state.apply(
            next(a for a in raised_state.legal_actions() if a.kind.value == "raise")
        )
    assert raised_state.current_player() == 0
    assert agent._opponent_for_state(raised_state, 0) == "seat:3"
    assert "seat:3" in agent.rationale(
        raised_state, 0, raised_state.legal_actions()[0]
    )

    restored = OpponentModelAgent()
    restored.restore_persistence_state(agent.persistence_state())
    assert restored.learning_summary() == agent.learning_summary()
    assert restored._modeled_profile("seat:2") == agent._modeled_profile("seat:2")

    legacy = OpponentModelAgent()
    legacy.set_opponent("table")
    legacy.observe_opponent_action(Action.fold(), "table")
    assert "legacy table aggregate" in legacy.rationale(
        state, 0, state.legal_actions()[0]
    )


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


def test_contextual_bandit_learns_and_persists_per_position_and_street():
    baseline = BanditAgent(exploration=0.0)
    baseline.set_opponent("table")
    baseline._arms["table"] = {
        name: _Arm(count=10, reward=10.0 if name == "tight_passive" else 0.0)
        for name in baseline.profiles
    }

    contextual = ContextualBanditAgent(exploration=0.0)
    contextual.set_opponent("table")
    streets = holdem_street_states()
    states = [(state, state.current_player()) for state in (streets[0], streets[1])]
    contexts = [
        contextual._context_key(state, player) for state, player in states
    ]
    assert contexts[0] != contexts[1]
    preferred = ("tight_passive", "loose_aggressive")
    for context, selected in zip(contexts, preferred, strict=True):
        contextual._arms[context] = {
            name: _Arm(count=10, reward=10.0 if name == selected else 0.0)
            for name in contextual.profiles
        }

    for (state, player), expected in zip(states, preferred, strict=True):
        baseline_action = baseline.act(state, player, random.Random(7))
        contextual_action = contextual.act(state, player, random.Random(7))
        assert baseline_action in state.legal_actions()
        assert contextual_action in state.legal_actions()
        assert baseline._selected == "tight_passive"
        assert contextual._selected_contexts[contextual._context_key(state, player)] == expected

    saved = contextual.persistence_state()
    restored = ContextualBanditAgent(exploration=0.0)
    restored.restore_persistence_state(saved)
    assert restored.persistence_state() == saved
    restored.observe_result(3.0)
    for context, selected in zip(contexts, preferred, strict=True):
        assert restored.learning_summary()[context][selected]["hands"] == 11
        assert restored.learning_summary()[context][selected]["mean_return"] == pytest.approx(
            round((10.0 + 3.0) / 11, 4)
        )
    assert restored.persistence_state()["selected_contexts"] == {}
    assert "relative position" in restored.rationale(
        states[1][0], states[1][1], states[1][0].legal_actions()[0]
    )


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


@pytest.mark.parametrize("key", HOLDEM_AGENTS)
def test_adapted_agents_ignore_hidden_cards_on_every_street(key):
    agent = fast_holdem_agent(key)
    agent.set_adaptive(True)
    agent.set_opponent("table")
    tuner = bind_tuner(agent)
    if tuner is not None:
        for _ in range(tuner.window):
            tuner.observe(1.0)
    for _ in range(4):
        agent.observe_opponent_action(Action.fold(), "table")
    if isinstance(agent, BanditAgent):
        state = holdem_street_states()[0]
        agent.act(state, state.current_player(), random.Random(1))
        agent.observe_result(1.0)

    for state in holdem_street_states():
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


def test_heuristic_rollout_mcts_ignores_hidden_cards_after_adaptation():
    agent = MCTSAgent(iterations=12, rollout_policy="heuristic")
    tuner = bind_tuner(agent)
    for _ in range(tuner.window):
        tuner.observe(1.0)
    for state in holdem_street_states():
        player = state.current_player()
        changed = _change_hidden_cards(state, player)
        assert state.information_set(player) == changed.information_set(player)
        for seed in (2, 19):
            action = agent.act(state, player, random.Random(seed))
            assert action in state.legal_actions()
            assert agent.act(changed, player, random.Random(seed)) == action
