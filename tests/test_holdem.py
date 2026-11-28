"""Texas Hold'em motoru testleri: blindlar, sokaklar, BB opsiyonu, showdown.

Hold'em, ``PokerRules`` genellemesinin en karmasik kullanicisidir:
blindlar (asimetrik baslangic), 4 bahis turu, kademeli board acilimi ve
7 kartli showdown. Bu dosya her birini ayri ayri dogrular.
"""

from __future__ import annotations

import random

import pytest

from poker.core.actions import Action, ActionKind
from poker.core.cards import Card, Suit
from poker.core.engine import Deal, IllegalActionError, PokerRules
from poker.core.games import HOLDEM
from tests.helpers import iter_tree

S, H, D, C = Suit.SPADES, Suit.HEARTS, Suit.DIAMONDS, Suit.CLUBS


def card(rank: int, suit: Suit) -> Card:
    return Card(rank, suit)


def holdem_deal(p0: tuple[Card, Card], p1: tuple[Card, Card], board: tuple[Card, ...]) -> Deal:
    return Deal(private=(*p0, *p1), public=board, cards_per_player=2)


BOARD_Q = (
    card(12, H),
    card(9, D),
    card(5, C),
    card(3, S),
    card(2, D),
)


def test_rules_validate_blinds_and_layout():
    assert HOLDEM.rules.blinds == (1, 2)
    assert HOLDEM.rules.num_rounds == 4
    assert HOLDEM.rules.cards_per_player == 2
    assert HOLDEM.rules.public_cards_by_round == (0, 3, 4, 5)
    assert not HOLDEM.enumerable


def test_ante_and_blinds_cannot_be_combined():
    with pytest.raises(ValueError):
        PokerRules(
            name="x",
            ante=1,
            blinds=(1, 2),
            bet_sizes=(2,),
            max_raises_per_round=1,
            deck=tuple(HOLDEM.rules.deck),
            showdown="high_card",
        )


def test_deal_requires_two_cards_per_player():
    with pytest.raises(ValueError):
        Deal(private=(card(2, S), card(3, S)), cards_per_player=2)


def test_blinds_are_posted_and_sb_acts_first():
    state = HOLDEM.initial_state(random.Random(1))
    assert state.contributions == (1, 2)
    assert state.pot == 3
    assert state.to_call == 1
    assert state.current_player() == 0


def test_sb_facing_big_blind_can_fold_call_or_raise():
    state = HOLDEM.initial_state(random.Random(1))
    kinds = {action.kind for action in state.legal_actions()}
    assert kinds == {ActionKind.FOLD, ActionKind.CALL, ActionKind.RAISE}


def test_big_blind_gets_the_option_after_a_call():
    state = HOLDEM.initial_state(random.Random(1))
    state = state.apply(Action.call(1))
    assert state.current_player() == 1  # BB hala konusuyor
    kinds = {action.kind for action in state.legal_actions()}
    assert kinds == {ActionKind.CHECK, ActionKind.RAISE}


def test_bb_option_raise_makes_it_four():
    state = HOLDEM.initial_state(random.Random(1))
    state = state.apply(Action.call(1)).apply(Action.raise_to(2))
    assert state.contributions == (2, 4)
    assert state.pot == 6


def test_checking_the_option_ends_the_preflop_round():
    state = HOLDEM.initial_state(random.Random(1))
    state = state.apply(Action.call(1)).apply(Action.check())
    assert state.round_index == 1
    assert len(state.revealed_public_cards) == 3


def test_postflop_first_to_act_is_the_big_blind():
    state = HOLDEM.initial_state(random.Random(1))
    state = state.apply(Action.call(1)).apply(Action.check())
    assert state.current_player() == 1  # BB (postflop ilk konusan)


def _passive(state):
    """Bahis acmadan devam eden aksiyon (check ya da call)."""
    for action in state.legal_actions():
        if action.kind in (ActionKind.CHECK, ActionKind.CALL):
            return action
    raise AssertionError("pasif aksiyon yok")


def test_board_reveals_progressively():
    state = HOLDEM.initial_state(random.Random(2))
    seen = {state.round_index: len(state.revealed_public_cards)}
    while not state.is_terminal:
        state = state.apply(_passive(state))
        seen[state.round_index] = len(state.revealed_public_cards)
    assert seen[0] == 0
    assert seen[1] == 3
    assert seen[2] == 4
    assert seen[3] == 5


def test_fold_before_flop_reveals_nothing():
    state = HOLDEM.initial_state(random.Random(3))
    state = state.apply(Action.fold())
    assert state.is_terminal
    assert state.revealed_public_cards == ()
    assert state.returns() == (-1.0, 1.0)


def test_all_streets_check_down_reaches_showdown():
    state = HOLDEM.initial_state(random.Random(4))
    state = state.apply(Action.call(1)).apply(Action.check())
    for _ in range(3):
        state = state.apply(Action.check()).apply(Action.check())
    assert state.is_terminal
    assert state.progress.folded is None
    assert len(state.revealed_public_cards) == 5
    assert sum(state.returns()) == pytest.approx(0.0)


def test_showdown_uses_best_five_of_seven():
    # P0: A K (board'da Q var) -> as yuksek; P1: Q Q -> uclu (Q x3)
    deal = holdem_deal(
        (card(14, S), card(13, S)),
        (card(12, S), card(12, C)),
        BOARD_Q,
    )
    state = HOLDEM.state_from_deal(deal)
    state = state.apply(Action.call(1)).apply(Action.check())
    for _ in range(3):
        state = state.apply(Action.check()).apply(Action.check())
    assert state.is_terminal
    assert state.showdown_winner() == 1  # uclu, as yuksekten guclu
    assert "Üçlü" in (state.showdown_hand_label(1) or "")


def test_flush_beats_straight_at_showdown():
    board = (
        card(10, S),
        card(9, S),
        card(2, S),
        card(7, H),
        card(3, D),
    )
    deal = holdem_deal(
        (card(14, S), card(5, S)),  # flos (maça)
        (card(13, H), card(8, D)),  # sirali (7-8-9-10-J)
        board,
    )
    state = HOLDEM.state_from_deal(deal)
    state = state.apply(Action.call(1)).apply(Action.check())
    for _ in range(3):
        state = state.apply(Action.check()).apply(Action.check())
    assert state.showdown_winner() == 0


def test_rounding_zero_sum_on_every_reachable_terminal():
    """Agac dolasimi: her terminal durumda para korunur."""
    deal = holdem_deal(
        (card(14, S), card(13, H)),
        (card(2, C), card(3, D)),
        BOARD_Q,
    )
    terminals = [s for s in iter_tree(HOLDEM.state_from_deal(deal)) if s.is_terminal]
    assert terminals
    for terminal in terminals:
        assert sum(terminal.returns()) == pytest.approx(0.0)
        assert terminal.pot == sum(terminal.contributions)


def test_raise_cap_is_enforced_preflop():
    """Limit Hold'em: BB dahil 4 bahis (3 yukseltme) sonrasi cap dolar."""
    state = HOLDEM.initial_state(random.Random(5))
    state = state.apply(Action.raise_to(2))  # SB -> 4
    state = state.apply(Action.raise_to(2))  # BB -> 6
    state = state.apply(Action.raise_to(2))  # SB -> 8
    kinds = {action.kind for action in state.legal_actions()}
    assert ActionKind.RAISE not in kinds
    assert ActionKind.CALL in kinds
    assert state.contributions == (8, 6)


def test_turn_and_river_use_big_bet_size():
    state = HOLDEM.initial_state(random.Random(6))
    state = state.apply(Action.call(1)).apply(Action.check())
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [2]

    state = state.apply(Action.check()).apply(Action.check())  # turn
    assert state.round_index == 2
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [4]

    state = state.apply(Action.check()).apply(Action.check())  # river
    assert state.round_index == 3
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [4]


def test_fold_is_illegal_when_nothing_to_call_postflop():
    state = HOLDEM.initial_state(random.Random(7))
    state = state.apply(Action.call(1)).apply(Action.check())
    with pytest.raises(IllegalActionError):
        state.apply(Action.fold())


def test_information_set_contains_both_hole_cards_and_suits():
    deal = holdem_deal(
        (card(14, S), card(14, H)),
        (card(2, C), card(3, D)),
        BOARD_Q,
    )
    state = HOLDEM.state_from_deal(deal)
    info = state.information_set(0)
    assert "A♠A♥" in info
    assert "A♥A♠" not in info  # sira sabit olmali


def test_sample_consistent_deal_respects_observation():
    state = HOLDEM.initial_state(random.Random(8))
    state = state.apply(Action.call(1)).apply(Action.check())  # flop acildi
    revealed = state.revealed_public_cards
    own = state.hole_cards(0)
    rng = random.Random(11)
    for _ in range(30):
        deal = HOLDEM.sample_consistent_deal(state, 0, rng)
        assert deal.hole_cards(0) == own
        assert deal.public[:3] == revealed
        assert len(set(deal.private + deal.public)) == 9  # 4 ozel + 5 board


def test_enumerate_deals_is_rejected_for_holdem():
    with pytest.raises(ValueError):
        HOLDEM.enumerate_deals()
