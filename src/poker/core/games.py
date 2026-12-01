"""Oyun tanimlari: Kuhn, Leduc ve dort oyunculu Texas Hold'em.

Kuhn poker
----------
3 kart (J, Q, K), her oyuncuya 1 kart, ante 1, tek bahis turu, bahis 1.
Kucuk oyun agaci sayesinde optimal strateji elle hesaplanabilir; ajan
karsilastirmasi ve metamorphic testing icin ideal bir oyuncak problemdir.

Leduc poker
-----------
6 kart (J, Q, K x 2 renk), her oyuncuya 1 kart, 1. turdan sonra 1 public kart.
Ante 1, 1. tur bahis 2, 2. tur bahis 4, tur basina 2 yukseltme.
Cift (private = public) yuksek karti yener.
"""

from __future__ import annotations

from poker.core.cards import kuhn_deck, leduc_deck, standard_deck
from poker.core.engine import (
    LimitPoker,
    PokerRules,
    SHOWDOWN_FIVE_OF_SEVEN,
    SHOWDOWN_HIGH_CARD,
    SHOWDOWN_PAIR,
)

KUHN_RULES = PokerRules(
    name="kuhn",
    ante=1,
    bet_sizes=(1,),
    max_raises_per_round=0,
    public_cards=0,
    deck=tuple(kuhn_deck()),
    showdown=SHOWDOWN_HIGH_CARD,
    round_names=("Tek tur",),
    description="Kuhn poker: 3 kart, tek bahis turu. Optimal strateji hesaplanabilir.",
)

LEDUC_RULES = PokerRules(
    name="leduc",
    ante=1,
    bet_sizes=(2, 4),
    max_raises_per_round=2,
    public_cards=1,
    deck=tuple(leduc_deck()),
    showdown=SHOWDOWN_PAIR,
    round_names=("Preflop", "Flop"),
    description="Leduc poker: 6 kart, 1 public kart, 2 bahis turu.",
)

HOLDEM_RULES = PokerRules(
    name="holdem",
    blinds=(1, 2),
    bet_sizes=(2, 2, 4, 4),
    max_raises_per_round=3,
    public_cards=5,
    public_cards_by_round=(0, 3, 4, 5),
    first_to_act=(2, 1, 1, 1),
    cards_per_player=2,
    player_count=4,
    deck=tuple(standard_deck()),
    showdown=SHOWDOWN_FIVE_OF_SEVEN,
    round_names=("Preflop", "Flop", "Turn", "River"),
    description=(
        "Four-player limit Texas Hold'em: each player receives 2 private cards, "
        "with 3 flop, 1 turn, and 1 river community card. The best five-card hand wins."
    ),
)

KUHN = LimitPoker(KUHN_RULES)
LEDUC = LimitPoker(LEDUC_RULES)
HOLDEM = LimitPoker(HOLDEM_RULES)

GAMES: dict[str, LimitPoker] = {"kuhn": KUHN, "leduc": LEDUC, "holdem": HOLDEM}


def get_game(name: str) -> LimitPoker:
    """Isimle oyun getirir; bilinmeyen isimde anlasilir hata verir."""
    try:
        return GAMES[name.lower()]
    except KeyError as exc:
        raise KeyError(f"Unknown game '{name}'. Valid games: {sorted(GAMES)}") from exc
