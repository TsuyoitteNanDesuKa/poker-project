"""Uretilen kart ve aksiyon dizileriyle poker degismezleri."""

from __future__ import annotations

import pytest
from hypothesis import given, settings, strategies as st

from poker.core.actions import Action, ActionKind
from poker.core.engine import Deal, IllegalActionError
from poker.core.games import HOLDEM, KUHN, LEDUC
from poker.core.hand_eval import best_five


@st.composite
def deals(draw, game):
    count = game.num_players * game.rules.cards_per_player + game.rules.public_cards
    cards = draw(st.lists(st.sampled_from(game.rules.deck), min_size=count, max_size=count, unique=True))
    private_count = game.num_players * game.rules.cards_per_player
    return Deal(
        tuple(cards[:private_count]),
        tuple(cards[private_count:]),
        game.rules.cards_per_player,
        num_players=game.num_players,
    )


@pytest.mark.parametrize("game", [KUHN, LEDUC, HOLDEM], ids=lambda game: game.rules.name)
@settings(max_examples=80, deadline=None)
@given(data=st.data())
def test_generated_legal_hands_conserve_chips_and_replay(game, data):
    deal = data.draw(deals(game), label="deal")
    state = game.state_from_deal(deal)
    while not state.is_terminal:
        before = state
        action = data.draw(st.sampled_from(state.legal_actions()), label="action")
        state = state.apply(action)
        assert state.history == before.history + (action,)
        assert all(after >= prior for prior, after in zip(before.contributions, state.contributions))
        assert state.pot == sum(state.contributions)
        assert game.state_from_deal(deal, state.history) == state
        assert len(state.history) <= 100

    assert state.legal_actions() == ()
    assert sum(state.returns()) == 0


@pytest.mark.parametrize("game", [KUHN, LEDUC, HOLDEM], ids=lambda game: game.rules.name)
@settings(max_examples=60, deadline=None)
@given(data=st.data())
def test_generated_illegal_actions_are_rejected(game, data):
    state = game.state_from_deal(data.draw(deals(game), label="deal"))
    while not state.is_terminal:
        candidates = [
            Action(kind, amount)
            for kind in ActionKind
            for amount in (0, 1, 999)
            if Action(kind, amount) not in state.legal_actions()
        ]
        illegal = data.draw(st.sampled_from(candidates), label="illegal action")
        with pytest.raises(IllegalActionError):
            state.apply(illegal)
        state = state.apply(data.draw(st.sampled_from(state.legal_actions()), label="legal action"))


@settings(max_examples=100, deadline=None)
@given(
    cards=st.lists(st.sampled_from(HOLDEM.rules.deck), min_size=7, max_size=7, unique=True),
    order=st.permutations(range(7)),
)
def test_best_five_is_invariant_under_card_permutation(cards, order):
    assert best_five(cards) == best_five([cards[index] for index in order])
