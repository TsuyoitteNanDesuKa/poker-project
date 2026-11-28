"""Kart modeli: iskambil karti, deste ve kartlara ozgu saf fonksiyonlar.

Bu modul motordan bagimsizdir. Tum fonksiyonlar deterministiktir; rastgelelik
gerektiginde disaridan ``random.Random`` ornegi verilir. Bu, testlerde
tekrarlanabilirligi (reproducibility) garanti eder.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum

MIN_RANK = 2
MAX_RANK = 14

RANK_LABELS = {10: "T", 11: "J", 12: "Q", 13: "K", 14: "A"}


class Suit(str, Enum):
    """Kart rengi. Deger olarak sembol tasir; UI'da dogrudan kullanilir."""

    SPADES = "\u2660"  # ♠
    HEARTS = "\u2665"  # ♥
    DIAMONDS = "\u2666"  # ♦
    CLUBS = "\u2663"  # ♣


def rank_label(rank: int) -> str:
    """2..14 araligindaki sayisal ranki okunabilir etikete cevirir."""
    return RANK_LABELS.get(rank, str(rank))


@dataclass(frozen=True)
class Card:
    """Degismez (immutable) oyun karti.

    Siralama icin ``sort_key`` kullanilir; ``Suit`` bir ``Enum`` oldugu icin
    dogrudan ``<`` karsilastirmasi yapmak yaniltici olabilir.
    """

    rank: int
    suit: Suit

    def __post_init__(self) -> None:
        if not isinstance(self.rank, int):
            raise TypeError("rank bir int olmalidir")
        if not MIN_RANK <= self.rank <= MAX_RANK:
            raise ValueError(f"rank {MIN_RANK}..{MAX_RANK} araliginda olmali, alindi: {self.rank}")
        if not isinstance(self.suit, Suit):
            raise TypeError("suit bir Suit uyesi olmalidir")

    @property
    def label(self) -> str:
        """Rank etiketi: 11 -> J, 12 -> Q, 13 -> K."""
        return rank_label(self.rank)

    def __str__(self) -> str:  # pragma: no cover - gorunum
        return f"{self.label}{self.suit.value}"

    def __repr__(self) -> str:  # pragma: no cover - gorunum
        return f"Card({self.label}{self.suit.value})"


def sort_key(card: Card) -> tuple[int, str]:
    """Kartlari ranka, esitlikte renge gore siralamak icin anahtar."""
    return (card.rank, card.suit.value)


def standard_deck() -> list[Card]:
    """52 kartlik standart deste (Texas Hold'em icin ileride kullanilacak)."""
    return [Card(rank, suit) for rank in range(MIN_RANK, MAX_RANK + 1) for suit in Suit]


def kuhn_deck() -> list[Card]:
    """Kuhn poker destesi: tek J, tek Q, tek K (3 kart)."""
    return [Card(11, Suit.SPADES), Card(12, Suit.HEARTS), Card(13, Suit.DIAMONDS)]


def leduc_deck() -> list[Card]:
    """Leduc poker destesi: J, Q, K ranklarinin her birinden iki kopya (6 kart).

    Ayni rankin iki rengi oyunda esdegerdir; bu yuzden bilgi kumeleri
    (information sets) yalnizca rank uzerinden tanimlanir.
    """
    return [
        Card(11, Suit.SPADES),
        Card(11, Suit.HEARTS),
        Card(12, Suit.SPADES),
        Card(12, Suit.HEARTS),
        Card(13, Suit.SPADES),
        Card(13, Suit.HEARTS),
    ]


class Deck:
    """Kart destesi; cekilen kartlar desteden dusulur.

    Ayni ``random.Random`` tohumu (seed) verildiginde ayni sira elde edilir.
    """

    def __init__(self, cards: list[Card], rng: random.Random | None = None) -> None:
        self._cards = list(cards)
        if len(set(self._cards)) != len(self._cards):
            raise ValueError("destede ayni karttan birden fazla olamaz")
        self._rng = rng if rng is not None else random.Random()

    def __len__(self) -> int:
        return len(self._cards)

    @property
    def cards(self) -> tuple[Card, ...]:
        return tuple(self._cards)

    def shuffle(self) -> None:
        self._rng.shuffle(self._cards)

    def draw(self, count: int = 1) -> list[Card]:
        """Desteden ``count`` kart ceker; yetersizse hata verir."""
        if count < 0:
            raise ValueError("count negatif olamaz")
        if count > len(self._cards):
            raise ValueError(f"destede {len(self._cards)} kart var, {count} istendi")
        drawn = self._cards[:count]
        del self._cards[:count]
        return drawn


def leduc_category(private: Card, public: Card) -> tuple[int, int]:
    """Leduc el kategorisi: ``(1, rank)`` = public kartla cift, ``(0, rank)`` = yuksek kart.

    Tuple'lar dogrudan karsilastirilabilir; cift her zaman yuksek karttan buyuktur.
    """
    if private.rank == public.rank:
        return (1, private.rank)
    return (0, private.rank)
