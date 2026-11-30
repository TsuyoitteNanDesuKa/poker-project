"""Rastgele ajan: tum yasal aksiyonlar arasinda sansa dayali secim.

Amac, diger ajanlarin "sifir noktasi" (baseline) olmaktir. Bir ajan rastgele
ajana karsi belirgin fark yaratamiyorsa, stratejisinin degeri sorgulanmalidir.

``bet_bias`` alani, adaptif simulasyonda ajanin "saldirganlik egilimi" olarak
ayarlanmasini saglar. ``None`` iken davranis tamamen esit olasilikli kalir
(geriye donuk uyumlu).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from poker.agents.base import BaseAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState

AGGRESSIVE_KINDS = (ActionKind.BET, ActionKind.RAISE)


@dataclass
class RandomAgent(BaseAgent):
    key = "random"
    label_tr = "Rastgele Oyuncu"
    description_tr = (
        "Tum yasal aksiyonlar arasindan esit olasilikla secer. "
        "Kartlarina bakmaz; yalnizca bir kiyas tabani (baseline) sunar."
    )
    bet_bias: float | None = None

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        if self.bet_bias is None:
            return legal[rng.randrange(len(legal))]

        # Ayarlanmis egilim: once saldirgan aksiyonlari dene, yoksa esit sec.
        aggressive = [action for action in legal if action.kind in AGGRESSIVE_KINDS]
        if aggressive and rng.random() < self.bet_bias:
            return aggressive[rng.randrange(len(aggressive))]
        return legal[rng.randrange(len(legal))]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        if self.bet_bias is None:
            return "Rastgele ajan kartlara bakmadigi icin secim tamamen sansa dayanir."
        return (
            "Rastgele ajan kartlara bakmaz; yalnizca ayarlanmis "
            f"saldirganlik egilimine (%{self.bet_bias * 100:.0f}) gore secer."
        )
