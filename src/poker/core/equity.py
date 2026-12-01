"""Kazanma olasiligi (equity) tahmini - Monte Carlo.

Bu modul ``core`` katmanindadir cunku hem ajanlar hem kocluk katmani kullanir.
Ajanlarin ``explain`` katmanina bagimli olmamasi icin (dairesel import riski)
hesaplama burada durur.

Temel fikir: oyuncunun gozlemiyle tutarli dunyalar orneklenir, her dunyada
showdown yapilir. Kucuk oyunlarda (Kuhn/Leduc) tum dunyalar numaralandirilir;
Texas Hold'em'de her ornekte yeni bir dunya cekilir.

Performans notu
---------------
Board tamamlandiysa (river) oyuncunun kendi eli **sabit**tir; bu yuzden bir
kez degerlendirilip dongude yeniden hesaplanmaz. Bu, river equity'sini
yaklasik iki kat hizlandirir.
"""

from __future__ import annotations

import random

from poker.core.engine import LimitPokerState
from poker.core.hand_eval import best_five


def estimate_equity(
    state: LimitPokerState, player: int, samples: int = 400, seed: int = 0
) -> float:
    """``player``in showdown'u kazanma olasiligi (0..1, beraberlik 0.5 sayilir).

    ``samples`` arttikca tahmin iyilesir; maliyet dogrusal buyur.
    """
    if samples <= 0:
        raise ValueError("samples pozitif olmali")

    game = state.game
    rng = random.Random(seed)
    worlds = game.consistent_deals(state, player) if game.enumerable else ()
    if game.enumerable and not worlds:  # pragma: no cover - savunma
        return 0.0

    seven_card = state.rules.showdown == "five_of_seven"
    board_complete = seven_card and state.has_full_board
    own_score = (
        best_five([*state.hole_cards(player), *state.revealed_public_cards])
        if board_complete
        else None
    )

    equity = 0.0
    for _ in range(samples):
        if worlds:
            deal = worlds[rng.randrange(len(worlds))]
        else:
            deal = game.sample_consistent_deal(state, player, rng)

        if own_score is not None:
            scores = [
                best_five([*deal.hole_cards(seat), *deal.public])
                for seat in range(state.rules.num_players)
            ]
            best = max(scores)
            winners = [seat for seat, score in enumerate(scores) if score == best]
            if player in winners:
                equity += 1.0 / len(winners)
        else:
            probe = game.state_from_deal(deal)
            winners = probe.showdown_winners()
            if player in winners:
                equity += 1.0 / len(winners)
    return equity / samples
