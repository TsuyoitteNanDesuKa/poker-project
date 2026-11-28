"""Rastgele ajan: tum yasal aksiyonlar arasinda esit olasilikla secer.

Amac, diger ajanlarin "sifir noktasi" (baseline) olmaktir. Bir ajan rastgele
ajana karsi belirgin fark yaratamiyorsa, stratejisinin degeri sorgulanmalidir.
"""

from __future__ import annotations

import random

from poker.agents.base import BaseAgent
from poker.core.actions import Action
from poker.core.engine import LimitPokerState


class RandomAgent(BaseAgent):
    key = "random"
    label_tr = "Rastgele Oyuncu"
    description_tr = (
        "Tum yasal aksiyonlar arasindan esit olasilikla secer. "
        "Kartlarina bakmaz; yalnizca bir kiyas tabani (baseline) sunar."
    )

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        return self._choose_legal(state, player, rng)

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        return "Rastgele ajan kartlara bakmadigi icin secim tamamen sansa dayanir."
