"""Poker el degerlendirici: 7 karttan en iyi 5'li eli bulur (Texas Hold'em icin).

Neden ayri modul?
-----------------
El degerlendirme, oyun motorundan **bagimsiz** saf bir fonksiyon kumesidir.
Bu sayede dogrudan test edilebilir (bilinen el siralari) ve Monte Carlo
equity hesabinda hizlica cagrilabilir.

Sirada 5'li kombinasyonlari tek tek skorlayip en buyugunu aliyoruz
(C(7,5) = 21 kombinasyon). Performans icin yeterli, dogrulamasi kolay.

Skor formati: ``(kategori, tiebreak1, tiebreak2, ...)`` — tuple'lar dogrudan
karsilastirilabilir. Kategori ne kadar yuksekse el o kadar gucludur.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from poker.core.cards import Card

# Kategoriler (buyukten kucuge)
STRAIGHT_FLUSH = 8
FOUR_OF_A_KIND = 7
FULL_HOUSE = 6
FLUSH = 5
STRAIGHT = 4
THREE_OF_A_KIND = 3
TWO_PAIR = 2
ONE_PAIR = 1
HIGH_CARD = 0

CATEGORY_LABELS_EN = {
    STRAIGHT_FLUSH: "Straight flush",
    FOUR_OF_A_KIND: "Four of a kind",
    FULL_HOUSE: "Full house",
    FLUSH: "Flush",
    STRAIGHT: "Straight",
    THREE_OF_A_KIND: "Three of a kind",
    TWO_PAIR: "Two pair",
    ONE_PAIR: "One pair",
    HIGH_CARD: "High card",
}

WHEEL_LOW = 5  # A-2-3-4-5 siralamasinin en yuksek karti


def _straight_high(ranks: set[int]) -> int | None:
    """Sirali (straight) varsa en yuksek kartini dondurur, yoksa None.

    A-2-3-4-5 (tekerlek) ozel durumu: as dusuk sayilir, en yuksek kart 5 olur.
    """
    if {14, 2, 3, 4, 5} <= ranks:
        return WHEEL_LOW
    ordered = sorted(ranks, reverse=True)
    for index in range(len(ordered) - 4):
        window = ordered[index : index + 5]
        if window[0] - window[4] == 4:  # 5 farkli rank, aralik tam 4 -> sirali
            return window[0]
    return None


def evaluate_five(cards: tuple[Card, ...] | list[Card]) -> tuple[int, ...]:
    """Tam olarak 5 kartlik bir eli skorlar."""
    if len(cards) != 5:
        raise ValueError(f"evaluate_five 5 kart bekler, {len(cards)} alindi")

    ranks = sorted((card.rank for card in cards), reverse=True)
    counts = Counter(ranks)
    # (adet, rank) buyukten kucuge: kare/uclu/cift once gelir
    groups = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)
    flush = len({card.suit for card in cards}) == 1
    straight_high = _straight_high(set(ranks))

    if flush and straight_high:
        return (STRAIGHT_FLUSH, straight_high)

    if groups[0][1] == 4:
        quad = groups[0][0]
        kicker = max(rank for rank in ranks if rank != quad)
        return (FOUR_OF_A_KIND, quad, kicker)

    if groups[0][1] == 3 and groups[1][1] == 2:
        return (FULL_HOUSE, groups[0][0], groups[1][0])

    if flush:
        return (FLUSH, *ranks)

    if straight_high:
        return (STRAIGHT, straight_high)

    if groups[0][1] == 3:
        trips = groups[0][0]
        kickers = sorted((r for r in ranks if r != trips), reverse=True)[:2]
        return (THREE_OF_A_KIND, trips, *kickers)

    if groups[0][1] == 2 and groups[1][1] == 2:
        high_pair, low_pair = sorted((groups[0][0], groups[1][0]), reverse=True)
        kicker = max(r for r in ranks if r not in (high_pair, low_pair))
        return (TWO_PAIR, high_pair, low_pair, kicker)

    if groups[0][1] == 2:
        pair = groups[0][0]
        kickers = sorted((r for r in ranks if r != pair), reverse=True)[:3]
        return (ONE_PAIR, pair, *kickers)

    return (HIGH_CARD, *ranks)


def best_five(cards: tuple[Card, ...] | list[Card]) -> tuple[int, ...]:
    """5 ile 7 kart arasindan en iyi 5'li eli skorlar.

    5 kart verilirse dogrudan degerlendirilir; 6-7 kartta tum 5'li
    kombinasyonlar denenir.
    """
    card_list = list(cards)
    if len(card_list) == 5:
        return evaluate_five(card_list)
    if not 5 <= len(card_list) <= 7:
        raise ValueError(f"best_five 5..7 kart bekler, {len(card_list)} alindi")
    return max(evaluate_five(combo) for combo in combinations(card_list, 5))


def hand_category(score: tuple[int, ...]) -> int:
    return score[0]


def hand_label_tr(score: tuple[int, ...]) -> str:
    """Convert a hand score to a readable label for coaching and results."""
    category = score[0]
    base = CATEGORY_LABELS_EN[category]
    if category == FOUR_OF_A_KIND:
        return f"{base} ({rank_name(score[1])})"
    if category == THREE_OF_A_KIND:
        return f"{base} ({rank_name(score[1])})"
    if category == ONE_PAIR:
        return f"{base} ({rank_name(score[1])})"
    if category == TWO_PAIR:
        return f"{base} ({rank_name(score[1])} and {rank_name(score[2])})"
    if category == FULL_HOUSE:
        return f"{base} ({rank_name(score[1])} over {rank_name(score[2])})"
    if category in (STRAIGHT, STRAIGHT_FLUSH):
        return f"{base} (high card: {rank_name(score[1])})"
    if category == FLUSH:
        return f"{base} (high card: {rank_name(score[1])})"
    return f"{base} ({rank_name(score[1])})"


def rank_name(rank: int) -> str:
    from poker.core.cards import rank_label

    return rank_label(rank)


def compare_hands(
    first: tuple[Card, ...] | list[Card], second: tuple[Card, ...] | list[Card]
) -> int:
    """Iki eli karsilastirir: 1 (birinci guclu), -1 (ikinci), 0 (berabere)."""
    score_a = best_five(first)
    score_b = best_five(second)
    if score_a == score_b:
        return 0
    return 1 if score_a > score_b else -1
