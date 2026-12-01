"""Ogretici katman testleri: equity, pot odds ve karsilastirmali tavsiye."""

from __future__ import annotations

import pytest

from poker.agents.mcts import MCTSAgent
from poker.core.actions import Action
from poker.core.games import KUHN
from poker.explain.coach import Coach, estimate_equity
from tests.helpers import kuhn_deal


@pytest.fixture(scope="module")
def coach() -> Coach:
    return Coach(mcts_iterations=40, equity_samples=120)


def test_equity_is_bounded_and_certain_for_best_card():
    best = estimate_equity(KUHN.state_from_deal(kuhn_deal(13, 11)), 0, samples=80, seed=1)
    worst = estimate_equity(KUHN.state_from_deal(kuhn_deal(11, 12)), 0, samples=80, seed=1)
    assert best == pytest.approx(1.0)
    assert worst == pytest.approx(0.0)


def test_compare_returns_all_approaches(coach: Coach):
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    result = coach.compare(state, 0, seed=3)
    keys = [approach.key for approach in result.approaches]
    assert keys == ["cfr", "mcts", "equity", "heuristic", "minimax"]
    assert 0.0 <= result.equity <= 1.0
    assert result.to_call == 0
    assert result.pot_odds == 0.0
    assert result.advice


def test_minimax_is_flagged_as_unfair(coach: Coach):
    result = coach.compare(KUHN.state_from_deal(kuhn_deal(13, 11)), 0, seed=2)
    minimax = next(a for a in result.approaches if a.key == "minimax")
    assert minimax.fair is False


def test_advice_says_calling_is_profitable_with_strong_hand(coach: Coach):
    # P0 bahis atti, P1 elinde K: kazanma sansi %100, pot odds %25.
    state = KUHN.state_from_deal(kuhn_deal(12, 13)).apply(Action.bet(1))
    result = coach.compare(state, 1, seed=4)
    assert result.to_call == 1
    assert result.equity > result.pot_odds
    assert "profitable" in result.advice


def test_advice_says_calling_is_losing_with_weak_hand(coach: Coach):
    # P0 bahis atti, P1 elinde J: kazanma sansi %0, pot odds %25.
    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1))
    result = coach.compare(state, 1, seed=5)
    assert result.equity < result.pot_odds
    assert "unprofitable" in result.advice


def test_explain_action_mentions_agent_and_rationale(coach: Coach):
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    agent = MCTSAgent(iterations=20)
    action = state.legal_actions()[0]
    text = coach.explain_action(state, 0, agent, action)
    assert agent.label_tr in text
    assert action.label_tr in text


def test_compare_rejects_terminal_state(coach: Coach):
    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1)).apply(Action.fold())
    with pytest.raises(ValueError):
        coach.compare(state, 0)
