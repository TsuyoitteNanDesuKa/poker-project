"""Leduc poker testleri: cift karsilastirmasi, public kart ve bahis limitleri."""

from __future__ import annotations

import pytest

from poker.core.actions import Action, ActionKind
from poker.core.games import LEDUC
from tests.helpers import iter_tree, leduc_deal


def test_leduc_has_120_deals():
    assert len(LEDUC.enumerate_deals()) == 120


def test_public_card_hidden_until_second_round():
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    assert state.revealed_public_cards == ()
    state = state.apply(Action.bet(2)).apply(Action.call(2))
    assert state.round_index == 1
    assert len(state.revealed_public_cards) == 1


def test_public_card_not_revealed_when_hand_ends_in_round_one():
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    state = state.apply(Action.bet(2)).apply(Action.fold())
    assert state.is_terminal
    assert state.revealed_public_cards == ()


def test_pair_beats_high_card_at_showdown():
    # P0: J + public J (cift), P1: K (yuksek kart) -> P0 kazanir
    state = LEDUC.state_from_deal(leduc_deal(11, 13, 11))
    state = state.apply(Action.check()).apply(Action.check())
    state = state.apply(Action.check()).apply(Action.check())
    assert state.is_terminal
    assert state.showdown_winner() == 0
    assert state.returns() == (1.0, -1.0)


def test_higher_high_card_wins_without_pairs():
    state = LEDUC.state_from_deal(leduc_deal(13, 12, 11))
    state = state.apply(Action.check()).apply(Action.check())
    state = state.apply(Action.check()).apply(Action.check())
    assert state.showdown_winner() == 0


def test_bet_sizes_follow_round():
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    bets = [a for a in state.legal_actions() if a.kind is ActionKind.BET]
    assert bets and bets[0].amount == 2

    postflop = state.apply(Action.check()).apply(Action.check())
    bets = [a for a in postflop.legal_actions() if a.kind is ActionKind.BET]
    assert bets and bets[0].amount == 4


def test_full_tree_states_are_consistent():
    for deal in LEDUC.enumerate_deals()[:12]:  # orneklem: tam liste testi uzun surer
        for state in iter_tree(LEDUC.state_from_deal(deal)):
            assert state.pot == sum(state.contributions)
            if state.is_terminal:
                assert sum(state.returns()) == pytest.approx(0.0)


def test_all_120_deals_reach_terminal_states():
    for deal in LEDUC.enumerate_deals():
        terminals = [s for s in iter_tree(LEDUC.state_from_deal(deal)) if s.is_terminal]
        assert terminals
        # Bahis kapanislari esit katki ile biter; showdown'da katkilar esittir.
        for terminal in terminals:
            if terminal.progress.folded is None:
                assert terminal.contributions[0] == terminal.contributions[1]


def test_round_two_betting_starts_with_player_zero():
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    state = state.apply(Action.bet(2)).apply(Action.call(2))
    assert state.current_player() == 0
    assert state.round_index == 1
