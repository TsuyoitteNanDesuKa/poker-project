"""El degerlendirici testleri: bilinen el siralari ve tie-break davranisi.

Bu dosya bir **referans oracle** kurar: pokerin standart el sirasi (royal flush
> kare > full house > flos > sirali > uclu > iki cift > cift > yuksek kart)
ve ayni kategori icindeki kicker karsilastirmalari.

Test verisi elle kurulur (``c(...)`` yardimcisi) ki okunabilir olsun.
"""

from __future__ import annotations

import itertools

import pytest

from poker.core.cards import Card, Suit
from poker.core.hand_eval import (
    FLUSH,
    FOUR_OF_A_KIND,
    FULL_HOUSE,
    HIGH_CARD,
    ONE_PAIR,
    STRAIGHT,
    STRAIGHT_FLUSH,
    THREE_OF_A_KIND,
    TWO_PAIR,
    best_five,
    compare_hands,
    evaluate_five,
    hand_label_tr,
)

S, H, D, C = Suit.SPADES, Suit.HEARTS, Suit.DIAMONDS, Suit.CLUBS


def c(spec: str) -> Card:
    """'KS' -> K maça, 'TH' -> 10 kupa gibi kisa kart tanimi."""
    ranks = {"2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
             "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14}
    suits = {"S": S, "H": H, "D": D, "C": C}
    return Card(ranks[spec[0].upper()], suits[spec[1].upper()])


def hand(specs: str) -> list[Card]:
    return [c(token) for token in specs.split()]


EXAMPLES = {
    STRAIGHT_FLUSH: "9S 8S 7S 6S 5S",
    FOUR_OF_A_KIND: "7S 7H 7D 7C 2S",
    FULL_HOUSE: "7S 7H 7D 3C 3S",
    FLUSH: "AS JS 8S 5S 2S",
    STRAIGHT: "9S 8H 7D 6C 5S",
    THREE_OF_A_KIND: "7S 7H 7D KC 2S",
    TWO_PAIR: "7S 7H 3D 3C AS",
    ONE_PAIR: "7S 7H KD 9C 2S",
    HIGH_CARD: "AS JH 8D 5C 2S",
}


@pytest.mark.parametrize(("category", "spec"), EXAMPLES.items())
def test_each_category_is_identified(category: int, spec: str):
    assert evaluate_five(hand(spec))[0] == category


def test_categories_are_strictly_ordered():
    ordered = [EXAMPLES[cat] for cat in sorted(EXAMPLES)]
    scores = [evaluate_five(hand(spec)) for spec in ordered]
    for lower, higher in zip(scores, scores[1:]):
        assert higher > lower


def test_royal_flush_is_straight_flush_with_ace_high():
    score = evaluate_five(hand("AS KS QS JS TS"))
    assert score == (STRAIGHT_FLUSH, 14)


def test_wheel_is_five_high_straight():
    assert evaluate_five(hand("AS 2H 3D 4C 5S")) == (STRAIGHT, 5)
    # Tekerlek, 6 tepeli siraliya kaybeder.
    assert evaluate_five(hand("2H 3D 4C 5S 6D")) > evaluate_five(hand("AS 2H 3D 4C 5S"))


def test_ace_three_four_five_without_deuce_is_not_a_straight():
    assert evaluate_five(hand("AS 3H 4D 5C 7S")) == (HIGH_CARD, 14, 7, 5, 4, 3)


def test_ace_two_four_five_six_is_not_a_wheel():
    assert evaluate_five(hand("AS 2H 4D 5C 6S")) == (HIGH_CARD, 14, 6, 5, 4, 2)


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("7S 7H 7D 7C 2S", (FOUR_OF_A_KIND, 7, 2)),
        ("7S 7H 7D 3C 3S", (FULL_HOUSE, 7, 3)),
        ("7S 7H 7D KC 2S", (THREE_OF_A_KIND, 7, 13, 2)),
        ("7S 7H 3D 3C AS", (TWO_PAIR, 7, 3, 14)),
        ("7S 7H KD 9C 2S", (ONE_PAIR, 7, 13, 9, 2)),
        ("AS JH 8D 5C 2S", (HIGH_CARD, 14, 11, 8, 5, 2)),
    ],
)
def test_evaluate_five_returns_complete_tiebreak_score(spec, expected):
    assert evaluate_five(hand(spec)) == expected


def test_pair_kicker_matters():
    assert evaluate_five(hand("7S 7H AC 9C 2S")) > evaluate_five(hand("7S 7H KC 9C 2S"))


def test_two_pair_higher_pair_wins_first():
    assert evaluate_five(hand("KS KH 3D 3C 2S")) > evaluate_five(hand("QS QH JD JC AS"))


def test_two_pair_uses_kicker():
    assert evaluate_five(hand("KS KH 3D 3C AS")) > evaluate_five(hand("KS KH 3D 3C QS"))


def test_full_house_compares_trips_before_pair():
    assert evaluate_five(hand("KS KH KD 3C 3S")) > evaluate_five(hand("QS QH QD AS AC"))


def test_flush_compares_ranks_in_order():
    assert evaluate_five(hand("AS KS 8S 5S 2S")) > evaluate_five(hand("AS QS JS TS 9S"))


def test_best_five_picks_straight_over_pairs_from_seven():
    # 7 kartta hem cift hem sirali var; sirali secilmeli.
    cards = hand("9S 9H 8D 7C 6S 5H 2C")
    score = best_five(cards)
    assert score[0] == STRAIGHT
    assert score[1] == 9


def test_best_five_finds_flush_inside_seven_cards():
    cards = hand("AS KS 9S 5S 2S 7H 7D")
    assert best_five(cards)[0] == FLUSH


def test_best_five_uses_both_hole_cards_when_useful():
    board = hand("AH KH QH 2C 3D")
    player = hand("JH TH")
    assert best_five(board + player) == (STRAIGHT_FLUSH, 14)


def test_playing_the_board_is_a_tie():
    board = hand("AS KS QS JS TS")
    a = [c("2H"), c("3D")]
    b = [c("4C"), c("5H")]
    assert compare_hands(board + a, board + b) == 0


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_evaluate_five_rejects_wrong_card_count(count: int):
    cards = [Card(rank, S) for rank in range(2, 2 + count)]
    with pytest.raises(ValueError):
        evaluate_five(cards)


@pytest.mark.parametrize("count", [1, 2, 3, 4, 8])
def test_best_five_rejects_out_of_range_counts(count: int):
    cards = [Card(2 + index, S) for index in range(count)]
    with pytest.raises(ValueError):
        best_five(cards)


def test_compare_hands_is_antisymmetric():
    strong = hand("AS AH AD AC KS")
    weak = hand("2S 2H 2D 2C 3S")
    assert compare_hands(strong, weak) == 1
    assert compare_hands(weak, strong) == -1


def test_evaluator_is_order_independent():
    cards = hand("AS KS QS JS TS")
    baseline = evaluate_five(cards)
    for permuted in itertools.islice(itertools.permutations(cards), 24):
        assert evaluate_five(list(permuted)) == baseline


def test_hand_label_is_human_readable():
    assert "Four of a kind" in hand_label_tr(evaluate_five(hand("7S 7H 7D 7C 2S")))
    assert "One pair" in hand_label_tr(evaluate_five(hand("7S 7H KD 9C 2S")))
    assert "Flush" in hand_label_tr(evaluate_five(hand("AS JS 8S 5S 2S")))
