"""Metamorfik testler (ISTQB AI Testing).

Metamorfik iliski (MR): dogru ciktiyi bilmedigimiz durumlarda, girdiyi
kontrollu bicimde degistirip ciktinin **nasil degismesi gerektigini**
dogrulariz. AI sistemlerinde "test oracle" eksikligine karsi en guclu
tekniklerden biridir.

Bu dosyadaki iliskiler:
    MR1  Renk izomorfizmi     : renk degisimi davranisi degistirmemeli
    MR2  Katki monotonlugu    : oyun ilerledikce katkilar azalmamali
    MR3  Kural genisletmesi   : daha fazla yukseltme izni yasal kumeyi buyutur
    MR4  Equity monotonlugu   : daha guclu kart daha yuksek kazanma sansi
    MR5  Tekrarlanabilirlik   : ayni tohum -> ayni el
    MR6  Deste permutasyonu   : dagitim kumesi deste sirasindan bagimsiz
    MR7  Tutarlilik           : consistent_deals ile uretilen dunyalar ayni
                                bilgi kumesine dusmeli
    MR8  Renk permutasyonu    : tum kartlara ayni renk permutasyonu uygulanirsa
                                kazanan degismemeli (Hold'em dahil)
    MR9  Board monotonlugu    : board buyudukce bilinen el gucu azalmamali
"""

from __future__ import annotations

import itertools
import copy
import math
import random
from collections import Counter
from dataclasses import replace

import pytest

from poker.agents.heuristic import HeuristicAgent
from poker.agents.minimax import MinimaxAgent
from poker.agents.tuning import bind_tuner
from poker.core.actions import Action, ActionKind
from poker.core.cards import Card, Suit
from poker.core.engine import Deal, LimitPoker, PokerRules
from poker.core.games import HOLDEM, KUHN, LEDUC
from poker.explain.coach import estimate_equity
from poker.match.runner import play_hand
from tests.helpers import (
    HOLDEM_AGENTS, fast_holdem_agent, holdem_street_states, iter_tree, kuhn_deal, leduc_deal,
)


# MR1 ---------------------------------------------------------------------
def test_mr1_suit_isomorphism_preserves_information_sets_and_decisions():
    """Ayni ranklar, farkli renkler -> ayni bilgi kumesi ve ayni karar."""
    deal_a = leduc_deal(13, 11, 12)
    deck = list(LEDUC.rules.deck)
    twin = {card: next(c for c in deck if c.rank == card.rank and c != card) for card in deck}
    deal_b = type(deal_a)(
        private=(twin[deal_a.private[0]], twin[deal_a.private[1]]),
        public=(twin[deal_a.public[0]],),
    )

    # On kosul: renkler farkli, ranklar ayni.
    assert [c.suit for c in deal_a.private + deal_a.public] != [
        c.suit for c in deal_b.private + deal_b.public
    ]
    assert [c.rank for c in deal_a.private + deal_a.public] == [
        c.rank for c in deal_b.private + deal_b.public
    ]

    agent = MinimaxAgent()
    histories: list[tuple[Action, ...]] = [
        (),
        (Action.check(),),
        (Action.bet(2),),
        (Action.check(), Action.check()),
        (Action.bet(2), Action.call(2)),
        (Action.bet(2), Action.call(2), Action.bet(4)),
    ]
    for history in histories:
        state_a = LEDUC.state_from_deal(deal_a, history)
        state_b = LEDUC.state_from_deal(deal_b, history)
        for player in (0, 1):
            assert state_a.information_set(player) == state_b.information_set(player)
        player = state_a.current_player()
        act_a = agent.act(state_a, player, random.Random(1))
        act_b = agent.act(state_b, player, random.Random(1))
        assert act_a.kind == act_b.kind


# MR2 ---------------------------------------------------------------------
def test_mr2_contributions_never_decrease_along_a_path():
    deal = leduc_deal(13, 11, 12)

    def walk(state):
        yield state
        if state.is_terminal:
            return
        for action in state.legal_actions():
            yield from walk(state.apply(action))

    for state in walk(LEDUC.state_from_deal(deal)):
        if state.history:
            previous = LEDUC.state_from_deal(deal, state.history[:-1])
            assert state.contributions[0] >= previous.contributions[0]
            assert state.contributions[1] >= previous.contributions[1]


# MR3 ---------------------------------------------------------------------
def test_mr3_more_raises_allowed_means_superset_of_legal_actions():
    strict = PokerRules(
        name=LEDUC.rules.name,
        ante=LEDUC.rules.ante,
        bet_sizes=LEDUC.rules.bet_sizes,
        max_raises_per_round=0,
        public_cards=LEDUC.rules.public_cards,
        deck=LEDUC.rules.deck,
        showdown=LEDUC.rules.showdown,
    )
    from poker.core.engine import LimitPoker

    loose_game = LEDUC
    strict_game = LimitPoker(strict)
    deal = leduc_deal(13, 11, 12)
    history = (Action.bet(2),)

    strict_actions = set(strict_game.state_from_deal(deal, history).legal_actions())
    loose_actions = set(loose_game.state_from_deal(deal, history).legal_actions())
    assert strict_actions.issubset(loose_actions)
    assert len(loose_actions) > len(strict_actions)


# MR4 ---------------------------------------------------------------------
def test_mr4_equity_is_monotone_in_own_card_rank():
    equity_k = estimate_equity(KUHN.state_from_deal(kuhn_deal(13, 11)), 0, samples=200, seed=1)
    equity_q = estimate_equity(KUHN.state_from_deal(kuhn_deal(12, 11)), 0, samples=200, seed=1)
    equity_j = estimate_equity(KUHN.state_from_deal(kuhn_deal(11, 12)), 0, samples=200, seed=1)
    assert equity_k > equity_q > equity_j


def test_mr4_pair_equity_exceeds_high_card_equity():
    """Public kart acildiktan sonra cift, yuksek karti gecmeli."""
    pair_state = LEDUC.state_from_deal(leduc_deal(11, 13, 11))
    high_state = LEDUC.state_from_deal(leduc_deal(11, 13, 12))
    # 1. turu paslasarak kapat -> public kart acilir
    pair_state = pair_state.apply(Action.check()).apply(Action.check())
    high_state = high_state.apply(Action.check()).apply(Action.check())

    pair = estimate_equity(pair_state, 0, samples=50, seed=2)
    high = estimate_equity(high_state, 0, samples=50, seed=2)
    assert pair > high


def test_mr4_higher_private_rank_is_not_monotone_when_pair_is_lost():
    paired = LEDUC.state_from_deal(leduc_deal(11, 13, 11))
    higher = LEDUC.state_from_deal(leduc_deal(12, 13, 11))
    for action in (Action.check(),) * 4:
        paired = paired.apply(action)
        higher = higher.apply(action)
    assert paired.showdown_winners() == (0,)
    assert higher.showdown_winners() == (1,)


# MR5 ---------------------------------------------------------------------
def test_mr5_same_seed_produces_identical_hand():
    first_state, first_record = play_hand(
        LEDUC, (HeuristicAgent(), HeuristicAgent()), random.Random(123)
    )
    second_state, second_record = play_hand(
        LEDUC, (HeuristicAgent(), HeuristicAgent()), random.Random(123)
    )
    assert first_record.actions == second_record.actions
    assert first_state.returns() == second_state.returns()
    assert first_state.deal == second_state.deal


# MR6 ---------------------------------------------------------------------
def test_mr6_deal_set_is_independent_of_deck_order():
    reversed_rules = PokerRules(
        name=LEDUC.rules.name,
        ante=LEDUC.rules.ante,
        bet_sizes=LEDUC.rules.bet_sizes,
        max_raises_per_round=LEDUC.rules.max_raises_per_round,
        public_cards=LEDUC.rules.public_cards,
        deck=tuple(reversed(LEDUC.rules.deck)),
        showdown=LEDUC.rules.showdown,
    )
    from poker.core.engine import LimitPoker

    assert set(LimitPoker(reversed_rules).enumerate_deals()) == set(LEDUC.enumerate_deals())


# MR7 ---------------------------------------------------------------------
@pytest.mark.parametrize("viewer", [0, 1])
def test_mr7_every_consistent_world_matches_viewer_information_set(viewer):
    deal = leduc_deal(13, 11, 12)
    for state in iter_tree(LEDUC.state_from_deal(deal)):
        if state.is_terminal:
            continue
        expected = state.information_set(viewer)
        for world in LEDUC.consistent_deals(state, viewer):
            probe = state.game.state_from_deal(world, state.history)
            assert probe.information_set(viewer) == expected

# ---------------------------------------------------------------------
# MR8: kuresel renk permutasyonu (Texas Hold'em)
# ---------------------------------------------------------------------
def _permute_suits(cards, mapping):
    from poker.core.cards import Card

    return [Card(card.rank, mapping[card.suit]) for card in cards]


def test_mr8_global_suit_permutation_preserves_showdown_winner():
    """Tum kartlara ayni renk permutasyonu uygulanirsa kazanan degismemeli.

    Bu, el degerlendiricinin renk **ozgurlugune** karsi degismez oldugunu
    kanitlar; flos/sirali floş gibi renge duyarli kategorilerde de gecerli
    olmali (cunku flos yapisi korunur).
    """
    from poker.core.cards import Suit
    from poker.core.engine import Deal

    suits = list(Suit)
    mapping = {suits[i]: suits[(i + 1) % 4] for i in range(4)}

    deals = []
    for seed in range(12):
        state = HOLDEM.initial_state(random.Random(seed))
        deals.append(state.deal)

    for deal in deals:
        plain = HOLDEM.state_from_deal(deal)
        permuted = HOLDEM.state_from_deal(
            Deal(
                private=tuple(_permute_suits(deal.private, mapping)),
                public=tuple(_permute_suits(deal.public, mapping)),
                cards_per_player=2,
                num_players=deal.num_players,
                button=deal.button,
            )
        )
        assert plain.showdown_winners() == permuted.showdown_winners()


def test_mr8b_multi_street_betting_does_not_change_winner_under_suit_permutation():
    """Renk permutasyonu altinda tam el sonucu (kazanc degil, kazanan) korunur."""
    from poker.core.cards import Suit
    from poker.core.engine import Deal

    suits = list(Suit)
    mapping = {suits[i]: suits[(i + 2) % 4] for i in range(4)}

    for seed in range(10):
        base = HOLDEM.initial_state(random.Random(seed))
        permuted_deal = Deal(
            private=tuple(_permute_suits(base.deal.private, mapping)),
            public=tuple(_permute_suits(base.deal.public, mapping)),
            cards_per_player=2,
            num_players=base.deal.num_players,
            button=base.deal.button,
        )
        plain = base
        shuffled = HOLDEM.state_from_deal(permuted_deal)
        while not plain.is_terminal:
            action = next(
                (action for action in plain.legal_actions() if action.kind is ActionKind.CHECK),
                None,
            )
            if action is None:
                action = next(
                    action
                    for action in plain.legal_actions()
                    if action.kind is ActionKind.CALL
                )
            plain = plain.apply(action)
            shuffled = shuffled.apply(action)
        assert plain.is_terminal and shuffled.is_terminal
        assert plain.showdown_winners() == shuffled.showdown_winners()
        assert plain.returns() == shuffled.returns()


def _relabel_state(state, mapping, *, couple_deck=False):
    cards = state.deal.private + state.deal.public
    transformed = _permute_suits(cards, mapping)
    deal = replace(
        state.deal,
        private=tuple(transformed[: len(state.deal.private)]),
        public=tuple(transformed[len(state.deal.private) :]),
    )
    game = state.game
    if couple_deck:
        game = LimitPoker(replace(
            game.rules, deck=tuple(_permute_suits(game.rules.deck, mapping))
        ))
    return game.state_from_deal(deal, state.history)


def _adapted_agent(key):
    agent = fast_holdem_agent(key)
    agent.set_adaptive(True)
    agent.set_opponent("table")
    tuner = bind_tuner(agent)
    if tuner is not None:
        for _ in range(tuner.window):
            tuner.observe(1.0)
    for _ in range(4):
        agent.observe_opponent_action(Action.fold(), "table")
    if key == "bandit":
        state = holdem_street_states()[0]
        agent.act(state, state.current_player(), random.Random(1))
        agent.observe_result(1.0)
    return agent


@pytest.mark.parametrize("key", HOLDEM_AGENTS)
def test_mr8_adaptive_agent_decisions_under_coupled_suit_permutations(key):
    agent = _adapted_agent(key)
    suits = tuple(Suit)
    for offset in (1, 2, 3):
        mapping = {suit: suits[(index + offset) % 4] for index, suit in enumerate(suits)}
        for state in holdem_street_states():
            transformed = _relabel_state(state, mapping, couple_deck=True)
            assert state.legal_actions() == transformed.legal_actions()
            assert state.current_player() == transformed.current_player()
            for seed in (2, 19):
                player = state.current_player()
                left = copy.deepcopy(agent).act(state, player, random.Random(seed))
                right = copy.deepcopy(agent).act(transformed, player, random.Random(seed))
                assert left in state.legal_actions()
                assert right in transformed.legal_actions()
                assert left == right


@pytest.mark.parametrize("key", HOLDEM_AGENTS)
def test_mr8_adaptive_agent_action_distributions_under_suit_permutation(key):
    agent = _adapted_agent(key)
    state = holdem_street_states()[1]
    suits = tuple(Suit)
    mapping = {suit: suits[(index + 1) % 4] for index, suit in enumerate(suits)}
    transformed = _relabel_state(state, mapping)
    assert state.legal_actions() == transformed.legal_actions()
    player = state.current_player()
    samples = 256
    counts = [Counter(), Counter()]
    for seed in range(samples):
        for index, current in enumerate((state, transformed)):
            action = copy.deepcopy(agent).act(
                current, player, random.Random(seed + index * 100000)
            )
            assert action in current.legal_actions()
            counts[index][action] += 1
    # Hoeffding bound on paired [-1, 1] indicators, Bonferroni over 9 agents
    # and at most 3 legal actions; family-wise alpha = 0.001.
    tolerance = math.sqrt(2 * math.log(2 * len(HOLDEM_AGENTS) * 3 / 0.001) / samples)
    for action in state.legal_actions():
        assert abs(counts[0][action] - counts[1][action]) / samples <= tolerance


def test_mr8_partial_recoloring_is_not_a_valid_suit_permutation():
    from poker.core.hand_eval import best_five

    flush = [
        Card(14, Suit.SPADES), Card(11, Suit.SPADES), Card(8, Suit.SPADES),
        Card(5, Suit.SPADES), Card(2, Suit.SPADES),
    ]
    recolored = flush[:-1] + [Card(2, Suit.HEARTS)]
    assert len(set(recolored)) == 5
    assert best_five(flush) > best_five(recolored)


def test_mr8_all_suit_permutations_preserve_tied_showdown_and_returns():
    board = tuple(Card(rank, Suit.SPADES) for rank in (10, 11, 12, 13, 14))
    private = tuple(
        Card(rank, suit)
        for suit, ranks in (
            (Suit.HEARTS, (2, 3)), (Suit.DIAMONDS, (4, 5)),
            (Suit.CLUBS, (6, 7)), (Suit.HEARTS, (8, 9)),
        )
        for rank in ranks
    )
    state = HOLDEM.state_from_deal(Deal(private, board, 2, 4))
    while not state.is_terminal:
        state = state.apply(next(
            action for action in state.legal_actions()
            if action.kind in (ActionKind.CHECK, ActionKind.CALL)
        ))
    assert state.showdown_winners() == (0, 1, 2, 3)
    assert state.returns() == (0.0, 0.0, 0.0, 0.0)
    for permutation in itertools.permutations(Suit):
        mapping = dict(zip(Suit, permutation, strict=True))
        transformed = _relabel_state(state, mapping)
        assert transformed.showdown_winners() == state.showdown_winners()
        assert transformed.returns() == state.returns()


# ---------------------------------------------------------------------
# MR9: board buyudukce el gucu azalmamali (kategori monotonlugu)
# ---------------------------------------------------------------------
def test_mr9_hand_category_never_decreases_as_board_grows():
    """Board'a kart eklendikce en iyi 5'li kategorinin dusmemesi gerekir.

    Daha fazla kart -> daha fazla 5'li kombinasyon; maksimum asla azalamaz.
    """
    from poker.core.hand_eval import best_five

    for seed in range(25):
        state = HOLDEM.initial_state(random.Random(seed))
        board = list(state.deal.public)
        hole = list(state.hole_cards(0))

        previous = None
        for size in (0, 3, 4, 5):
            cards = hole + board[:size]
            if len(cards) < 5:
                continue
            category = best_five(cards)[0]
            if previous is not None:
                assert category >= previous
            previous = category
