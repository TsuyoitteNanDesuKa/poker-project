"""Texas Hold'em motoru testleri: blindlar, sokaklar, BB opsiyonu, showdown.

Hold'em, ``PokerRules`` genellemesinin en karmasik kullanicisidir:
blindlar (asimetrik baslangic), 4 bahis turu, kademeli board acilimi ve
7 kartli showdown. Bu dosya her birini ayri ayri dogrular.
"""

from __future__ import annotations

import random

import pytest

from poker.core.cards import standard_deck
from poker.core.actions import Action, ActionKind
from poker.core.cards import Card, Suit
from poker.core.engine import Deal, IllegalActionError, LimitPoker, PokerRules
from poker.core import equity
from poker.core.equity import estimate_equity
from poker.core.games import HOLDEM, LEDUC
from tests.helpers import leduc_deal

S, H, D, C = Suit.SPADES, Suit.HEARTS, Suit.DIAMONDS, Suit.CLUBS


def card(rank: int, suit: Suit) -> Card:
    return Card(rank, suit)


def holdem_deal(
    p0: tuple[Card, Card],
    p1: tuple[Card, Card],
    board: tuple[Card, ...],
    p2: tuple[Card, Card] | None = None,
    p3: tuple[Card, Card] | None = None,
) -> Deal:
    used = set((*p0, *p1, *board))
    remaining = [candidate for candidate in standard_deck() if candidate not in used]
    p2 = p2 or (remaining.pop(0), remaining.pop(0))
    used.update(p2)
    remaining = [candidate for candidate in remaining if candidate not in used]
    p3 = p3 or (remaining.pop(0), remaining.pop(0))
    return Deal(
        private=(*p0, *p1, *p2, *p3),
        public=board,
        cards_per_player=2,
        num_players=4,
    )


BOARD_Q = (
    card(12, H),
    card(9, D),
    card(5, C),
    card(3, S),
    card(2, D),
)


def test_rules_validate_blinds_and_layout():
    assert HOLDEM.rules.blinds == (1, 2)
    assert HOLDEM.num_players == 4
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
    state = HOLDEM.initial_state(random.Random(1), button=0)
    assert state.contributions == (1, 2, 0, 0)
    assert state.pot == 3
    assert state.to_call == 2
    assert state.current_player() == 2


def test_button_rotates_blinds_and_preflop_position():
    for button in range(4):
        state = HOLDEM.initial_state(random.Random(button), button=button)
        assert state.contributions[button] == 1
        assert state.contributions[(button + 1) % 4] == 2
        assert state.current_player() == (button + 2) % 4


def test_first_preflop_player_can_fold_call_or_raise():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    kinds = {action.kind for action in state.legal_actions()}
    assert kinds == {ActionKind.FOLD, ActionKind.CALL, ActionKind.RAISE}


def test_big_blind_gets_the_option_after_a_call():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(Action.call(2)).apply(Action.call(2)).apply(Action.call(1))
    assert state.current_player() == 1  # BB hala konusuyor
    kinds = {action.kind for action in state.legal_actions()}
    assert kinds == {ActionKind.CHECK, ActionKind.RAISE}


def test_bb_option_raise_makes_it_four():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(Action.call(2)).apply(Action.call(2)).apply(Action.call(1))
    state = state.apply(Action.raise_to(2))
    assert state.contributions == (2, 4, 2, 2)
    assert state.pot == 10


def test_checking_the_option_ends_the_preflop_round():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(Action.call(2)).apply(Action.call(2)).apply(Action.call(1))
    state = state.apply(Action.check())
    assert state.round_index == 1
    assert len(state.revealed_public_cards) == 3


def test_postflop_first_to_act_is_the_big_blind():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(Action.call(2)).apply(Action.call(2)).apply(Action.call(1))
    state = state.apply(Action.check())
    assert state.current_player() == 1  # BB (postflop ilk konusan)


def test_postflop_action_skips_a_folded_first_player():
    state = HOLDEM.initial_state(random.Random(1), button=0)
    state = state.apply(Action.raise_to(2))  # seat 2 opens
    state = state.apply(Action.call(4))  # seat 3
    state = state.apply(Action.call(3))  # button
    state = state.apply(Action.fold())  # big blind
    assert state.round_index == 1
    assert state.current_player() == 2


def _passive(state):
    """Bahis acmadan devam eden aksiyon (check ya da call)."""
    for action in state.legal_actions():
        if action.kind in (ActionKind.CHECK, ActionKind.CALL):
            return action
    raise AssertionError("pasif aksiyon yok")


@pytest.mark.parametrize(
    ("board", "hole_cards", "expected"),
    [
        (
            (card(14, S), card(13, S), card(12, S), card(11, S), card(10, S)),
            (card(2, H), card(3, D)),
            0.25,
        ),
        (
            (card(13, S), card(12, S), card(11, S), card(10, S), card(2, H)),
            (card(14, S), card(3, D)),
            1.0,
        ),
    ],
)
def test_river_equity_counts_repeated_wins_and_splits(board, hole_cards, expected):
    deal = holdem_deal(hole_cards, (card(4, H), card(5, D)), board)
    state = HOLDEM.state_from_deal(deal)
    while state.round_index < 3:
        state = state.apply(_passive(state))

    assert estimate_equity(state, 0, samples=8, seed=7) == pytest.approx(expected)


def test_equity_forwards_seed_to_hidden_deal_sampler(monkeypatch):
    state = HOLDEM.initial_state(random.Random(41), button=0)
    provided_seeds = []
    python_random = random.Random

    class SeedRecordingRandom(python_random):
        def __init__(self, seed=None):
            provided_seeds.append(seed)
            super().__init__(seed)

    monkeypatch.setattr(equity.random, "Random", SeedRecordingRandom)

    estimate_equity(state, 0, samples=1)
    estimate_equity(state, 0, samples=1, seed=37)

    assert provided_seeds == [0, 37]


@pytest.mark.parametrize("samples", [0, -1])
def test_equity_rejects_nonpositive_sample_count(samples):
    state = HOLDEM.initial_state(random.Random(41), button=0)

    with pytest.raises(ValueError, match="samples"):
        estimate_equity(state, 0, samples=samples)


def test_board_reveals_progressively():
    state = HOLDEM.initial_state(random.Random(2), button=0)
    seen = {state.round_index: len(state.revealed_public_cards)}
    while not state.is_terminal:
        state = state.apply(_passive(state))
        seen[state.round_index] = len(state.revealed_public_cards)
    assert seen[0] == 0
    assert seen[1] == 3
    assert seen[2] == 4
    assert seen[3] == 5


def test_fold_before_flop_reveals_nothing():
    state = HOLDEM.initial_state(random.Random(3), button=0)
    state = state.apply(Action.fold()).apply(Action.fold()).apply(Action.fold())
    assert state.is_terminal
    assert state.revealed_public_cards == ()
    assert sum(state.returns()) == pytest.approx(0.0)
    assert sum(value > 0 for value in state.returns()) == 1


def _check_preflop(state):
    while state.round_index == 0 and not state.is_terminal:
        state = state.apply(_passive(state))
    return state


def test_all_streets_check_down_reaches_showdown():
    state = _check_preflop(HOLDEM.initial_state(random.Random(4), button=0))
    for _ in range(3):
        for _ in range(4):
            state = state.apply(Action.check())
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
    state = _check_preflop(HOLDEM.state_from_deal(deal))
    for _ in range(3):
        for _ in range(4):
            state = state.apply(Action.check())
    assert state.is_terminal
    assert state.showdown_winner() == 1  # uclu, as yuksekten guclu
    assert "Three of a kind" in (state.showdown_hand_label(1) or "")


def test_board_tie_splits_pot_between_all_four_players():
    board = tuple(card(rank, S) for rank in (2, 3, 4, 5, 6))
    deal = holdem_deal(
        (card(14, H), card(13, H)),
        (card(14, D), card(13, D)),
        board,
        (card(14, C), card(13, C)),
        (card(12, H), card(11, H)),
    )
    state = _check_preflop(HOLDEM.state_from_deal(deal))
    for _ in range(3):
        for _ in range(4):
            state = state.apply(Action.check())
    assert state.showdown_winners() == (0, 1, 2, 3)
    assert state.showdown_winner() is None
    assert state.returns() == pytest.approx((0.0, 0.0, 0.0, 0.0))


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
    state = _check_preflop(HOLDEM.state_from_deal(deal))
    for _ in range(3):
        for _ in range(4):
            state = state.apply(Action.check())
    assert state.showdown_winner() == 0


def test_rounding_zero_sum_on_every_reachable_terminal():
    """Agac dolasimi: her terminal durumda para korunur."""
    deal = holdem_deal(
        (card(14, S), card(13, H)),
        (card(2, C), card(3, D)),
        BOARD_Q,
    )
    rng = random.Random(12)
    state = HOLDEM.state_from_deal(deal)
    terminals = []
    for _ in range(50):
        state = HOLDEM.state_from_deal(deal)
        while not state.is_terminal:
            legal = state.legal_actions()
            state = state.apply(legal[rng.randrange(len(legal))])
        terminals.append(state)
    for terminal in terminals:
        assert sum(terminal.returns()) == pytest.approx(0.0)
        assert terminal.pot == sum(terminal.contributions)


def test_raise_cap_is_enforced_preflop():
    """Limit Hold'em: BB dahil 4 bahis (3 yukseltme) sonrasi cap dolar."""
    state = HOLDEM.initial_state(random.Random(5), button=0)
    state = state.apply(Action.raise_to(2))  # UTG -> 4
    state = state.apply(Action.raise_to(2))  # next player -> 6
    state = state.apply(Action.raise_to(2))  # button -> 8
    kinds = {action.kind for action in state.legal_actions()}
    assert ActionKind.RAISE not in kinds
    assert ActionKind.CALL in kinds
    assert state.contributions == (8, 2, 4, 6)


def test_turn_and_river_use_big_bet_size():
    state = _check_preflop(HOLDEM.initial_state(random.Random(6), button=0))
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [2]

    for _ in range(4):
        state = state.apply(Action.check())  # turn
    assert state.round_index == 2
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [4]

    for _ in range(4):
        state = state.apply(Action.check())  # river
    assert state.round_index == 3
    assert [a.amount for a in state.legal_actions() if a.kind is ActionKind.BET] == [4]


def test_fold_is_illegal_when_nothing_to_call_postflop():
    state = _check_preflop(HOLDEM.initial_state(random.Random(7), button=0))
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


def test_information_set_hides_opponent_cards_and_tracks_revealed_board():
    own = (card(14, S), card(13, H))
    state = HOLDEM.state_from_deal(
        holdem_deal(own, (card(2, C), card(3, D)), BOARD_Q)
    )
    different_opponent = HOLDEM.state_from_deal(
        holdem_deal(own, (card(4, H), card(6, D)), BOARD_Q)
    )
    different_board = HOLDEM.state_from_deal(
        holdem_deal(
            own,
            (card(2, C), card(3, D)),
            (card(10, C), card(9, H), card(8, D), card(7, S), card(6, C)),
        )
    )

    flop = _check_preflop(state)
    flop_with_different_opponent = _check_preflop(different_opponent)
    flop_with_different_board = _check_preflop(different_board)

    information_set = flop.information_set(0)
    assert flop_with_different_opponent.information_set(0) == information_set
    assert flop_with_different_board.information_set(0) != information_set
    assert "pQ♥-9♦-5♣" in information_set


def test_sample_consistent_deal_respects_observation():
    state = _check_preflop(HOLDEM.initial_state(random.Random(8), button=0))
    revealed = state.revealed_public_cards
    own = state.hole_cards(0)
    rng = random.Random(11)
    for _ in range(30):
        deal = HOLDEM.sample_consistent_deal(state, 0, rng)
        assert deal.hole_cards(0) == own
        assert deal.public[:3] == revealed
        assert len(deal.private) == 8
        assert len(deal.public) == 5
        assert len(set(deal.private + deal.public)) == 13  # 8 ozel + 5 board


def test_sample_consistent_deal_draws_only_needed_cards():
    state = _check_preflop(HOLDEM.initial_state(random.Random(8), button=0))
    requested_counts = []
    python_random = random.Random

    class SampleRecordingRandom(python_random):
        def sample(self, population, k, *, counts=None):
            requested_counts.append(k)
            return super().sample(population, k, counts=counts)

    HOLDEM.sample_consistent_deal(state, 0, SampleRecordingRandom(11))

    expected_count = (
        (HOLDEM.rules.num_players - 1) * HOLDEM.rules.cards_per_player
        + HOLDEM.rules.public_cards
        - len(state.revealed_public_cards)
    )
    assert requested_counts == [expected_count]


def test_initial_state_creates_rng_when_omitted():
    state = HOLDEM.initial_state()
    assert len(state.deal.private) == 8
    assert len(state.deal.public) == 5


def test_initial_state_uses_rng_to_choose_default_button():
    class FixedButtonRandom:
        def shuffle(self, values):
            pass

        def randrange(self, stop):
            return stop - 1

    state = HOLDEM.initial_state(FixedButtonRandom())
    assert state.deal.button == HOLDEM.num_players - 1


def test_equity_uses_default_sample_count(monkeypatch):
    state = HOLDEM.initial_state(random.Random(41), button=0)
    calls = 0
    sample_deal = LimitPoker.sample_consistent_deal

    def count_samples(game, state, viewer, rng):
        nonlocal calls
        calls += 1
        return sample_deal(game, state, viewer, rng)

    monkeypatch.setattr(LimitPoker, "sample_consistent_deal", count_samples)
    estimate_equity(state, 0, seed=13)

    assert calls == 400


def test_equity_splits_ties_in_enumerated_nonriver_game(monkeypatch):
    deal = leduc_deal(13, 13, 12)
    state = LEDUC.state_from_deal(deal)
    monkeypatch.setattr(
        LimitPoker,
        "consistent_deals",
        lambda game, observed_state, viewer: (deal,),
    )

    assert estimate_equity(state, 0, samples=1) == pytest.approx(0.5)


def test_enumerate_deals_is_rejected_for_holdem():
    with pytest.raises(ValueError):
        HOLDEM.enumerate_deals()
