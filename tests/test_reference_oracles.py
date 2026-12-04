"""Analytical reference policies for the two-player research games."""

import pytest

from poker.core.actions import ActionKind
from poker.core.games import KUHN, LEDUC
from poker.match.metrics import profile_exploitability, profile_value


def _kuhn_equilibrium(state, player):
    rank = state.private_card(player).rank
    history = state.history
    if player == 0 and not history:
        aggressive = {11: 1 / 3, 12: 0.0, 13: 1.0}[rank]
    elif player == 1 and history[0].kind is ActionKind.CHECK:
        aggressive = {11: 1 / 3, 12: 0.0, 13: 1.0}[rank]
    elif player == 1:
        aggressive = {11: 0.0, 12: 1 / 3, 13: 1.0}[rank]
    else:
        aggressive = {11: 0.0, 12: 2 / 3, 13: 1.0}[rank]
    return {
        action: aggressive if action.kind in (ActionKind.BET, ActionKind.CALL)
        else 1.0 - aggressive
        for action in state.legal_actions()
    }


def test_kuhn_analytical_equilibrium_has_known_value_and_zero_nashconv():
    assert profile_value(KUHN, _kuhn_equilibrium) == pytest.approx((-1 / 18, 1 / 18))
    assert profile_exploitability(KUHN, _kuhn_equilibrium) == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("game", [KUHN, LEDUC], ids=["kuhn", "leduc"])
def test_exact_checkdown_and_bet_fold_reference_values(game):
    def checkdown(state, player):
        return {
            action: float(action.kind in (ActionKind.CHECK, ActionKind.CALL))
            for action in state.legal_actions()
        }

    def bet_fold(state, player):
        desired = ActionKind.BET if player == 0 else ActionKind.FOLD
        return {action: float(action.kind is desired) for action in state.legal_actions()}

    # Equal antes and symmetric deals make a universal checkdown worth zero.
    assert profile_value(game, checkdown) == pytest.approx((0.0, 0.0), abs=1e-12)
    # Player 0 bets immediately and player 1 folds, conceding one ante.
    assert profile_value(game, bet_fold) == pytest.approx((1.0, -1.0))


@pytest.mark.parametrize("game", [KUHN, LEDUC], ids=["kuhn", "leduc"])
def test_non_equilibrium_reference_is_exploitable(game):
    def always_passive(state, player):
        return {
            action: float(action.kind in (ActionKind.CHECK, ActionKind.FOLD))
            for action in state.legal_actions()
        }

    # Each player can bet at the first opportunity and win the opponent's ante.
    assert profile_exploitability(game, always_passive) == pytest.approx(2.0)
