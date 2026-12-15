"""Kart modeli testleri (birim + sinir degeri)."""

from __future__ import annotations

import random
from collections import Counter

import pytest

from poker.core.cards import (
    Card,
    Deck,
    Suit,
    kuhn_deck,
    leduc_category,
    leduc_deck,
    rank_label,
    sort_key,
    standard_deck,
)


def test_rank_label_bounds():
    assert rank_label(2) == "2"
    assert rank_label(10) == "T"
    assert rank_label(11) == "J"
    assert rank_label(14) == "A"


@pytest.mark.parametrize("rank", [1, 0, -1, 15, 20])
def test_card_rejects_out_of_range_rank(rank: int):
    with pytest.raises(ValueError):
        Card(rank, Suit.SPADES)


def test_card_rejects_non_int_rank():
    with pytest.raises(TypeError):
        Card("K", Suit.SPADES)


def test_card_rejects_bad_suit():
    with pytest.raises(TypeError):
        Card(10, "\u2660")


def test_card_is_hashable_and_frozen():
    card = Card(11, Suit.HEARTS)
    assert card == Card(11, Suit.HEARTS)
    assert card in {card}
    with pytest.raises(Exception):
        card.rank = 12  # type: ignore[misc]


def test_deck_sizes():
    assert len(standard_deck()) == 52
    assert len(kuhn_deck()) == 3
    assert len(leduc_deck()) == 6


def test_kuhn_deck_contains_one_jack_queen_and_king():
    assert [card.rank for card in kuhn_deck()] == [11, 12, 13]


def test_leduc_deck_contains_two_distinct_cards_of_each_rank():
    deck = leduc_deck()

    assert Counter(card.rank for card in deck) == {11: 2, 12: 2, 13: 2}
    assert len(set(deck)) == 6


def test_deck_has_no_duplicates():
    deck = standard_deck()
    assert len(set(deck)) == len(deck)


def test_deck_shuffle_is_deterministic_with_seed():
    first = Deck(standard_deck(), random.Random(7))
    second = Deck(standard_deck(), random.Random(7))
    first.shuffle()
    second.shuffle()
    assert first.cards == second.cards


def test_deck_draw_removes_cards_and_validates_count():
    deck = Deck(kuhn_deck(), random.Random(1))
    drawn = deck.draw(2)
    assert len(drawn) == 2
    assert len(deck) == 1
    with pytest.raises(ValueError):
        deck.draw(5)
    with pytest.raises(ValueError):
        deck.draw(-1)


def test_deck_draw_defaults_to_one_card():
    deck = Deck(kuhn_deck(), random.Random(1))

    assert deck.draw() == [kuhn_deck()[0]]
    assert len(deck) == 2


def test_deck_draw_zero_returns_no_cards_without_mutating_deck():
    deck = Deck(kuhn_deck(), random.Random(1))
    before = deck.cards

    assert deck.draw(0) == []
    assert deck.cards == before


def test_deck_can_draw_all_remaining_cards():
    deck = Deck(kuhn_deck(), random.Random(1))
    expected = list(deck.cards)

    assert deck.draw(len(deck)) == expected
    assert len(deck) == 0


def test_deck_without_injected_rng_can_shuffle():
    deck = Deck(kuhn_deck())

    deck.shuffle()

    assert len(deck) == 3
    assert set(deck.cards) == set(kuhn_deck())


def test_deck_rejects_duplicate_cards():
    card = Card(11, Suit.SPADES)
    with pytest.raises(ValueError):
        Deck([card, card])


def test_sort_key_orders_by_rank_then_suit():
    cards = [Card(13, Suit.SPADES), Card(11, Suit.HEARTS), Card(11, Suit.CLUBS)]
    ordered = sorted(cards, key=sort_key)
    assert [c.rank for c in ordered] == [11, 11, 13]


@pytest.mark.parametrize(
    ("private_rank", "public_rank", "expected_category"),
    [(11, 11, 1), (13, 13, 1), (11, 13, 0), (13, 11, 0), (12, 12, 1)],
)
def test_leduc_category(private_rank: int, public_rank: int, expected_category: int):
    category, _ = leduc_category(Card(private_rank, Suit.SPADES), Card(public_rank, Suit.HEARTS))
    assert category == expected_category


def test_pair_beats_high_card_regardless_of_rank():
    pair_of_jacks = leduc_category(Card(11, Suit.SPADES), Card(11, Suit.HEARTS))
    king_high = leduc_category(Card(13, Suit.SPADES), Card(12, Suit.HEARTS))
    assert pair_of_jacks > king_high


def test_higher_high_card_wins():
    king = leduc_category(Card(13, Suit.SPADES), Card(11, Suit.HEARTS))
    queen = leduc_category(Card(12, Suit.SPADES), Card(11, Suit.HEARTS))
    assert king > queen
