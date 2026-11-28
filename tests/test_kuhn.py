"""Kuhn poker testleri: bilinen sonuclar ve tam agac dogrulamasi."""

from __future__ import annotations

import pytest

from poker.core.actions import Action, ActionKind
from poker.core.games import KUHN
from tests.helpers import iter_tree, kuhn_deal


def test_kuhn_has_six_deals():
    assert len(KUHN.enumerate_deals()) == 6


def test_showdown_result_is_exact():
    # P0: Q, P1: K -> paslasma sonunda K kazanir, ante 1
    state = KUHN.state_from_deal(kuhn_deal(12, 13))
    state = state.apply(Action.check()).apply(Action.check())
    assert state.is_terminal
    assert state.showdown_winner() == 1
    assert state.returns() == (-1.0, 1.0)


def test_fold_gives_pot_to_aggressor():
    # P0: J, P1: K. P0 bahis, P1 cekilir -> P0 sadece ante kazanir
    state = KUHN.state_from_deal(kuhn_deal(11, 13))
    state = state.apply(Action.bet(1)).apply(Action.fold())
    assert state.returns() == (1.0, -1.0)


def test_call_after_bet_settles_full_stake():
    # P0: Q, P1: K. Gorusme -> 2 fiş
    state = KUHN.state_from_deal(kuhn_deal(12, 13))
    state = state.apply(Action.bet(1)).apply(Action.call(1))
    assert state.pot == 4
    assert state.returns() == (-2.0, 2.0)


def test_check_raise_line_is_legal():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    state = state.apply(Action.check()).apply(Action.bet(1))
    assert state.current_player() == 0
    kinds = {action.kind for action in state.legal_actions()}
    assert kinds == {ActionKind.FOLD, ActionKind.CALL}


def test_full_tree_is_finite_and_zero_sum():
    for deal in KUHN.enumerate_deals():
        terminals = [s for s in iter_tree(KUHN.state_from_deal(deal)) if s.is_terminal]
        assert terminals
        for terminal in terminals:
            assert sum(terminal.returns()) == pytest.approx(0.0)
            assert terminal.pot <= 4


def test_max_stake_is_four_chips():
    max_pot = 0
    for deal in KUHN.enumerate_deals():
        for state in iter_tree(KUHN.state_from_deal(deal)):
            if state.is_terminal:
                max_pot = max(max_pot, state.pot)
    assert max_pot == 4
