"""Ajan arayuzu ve yardimci taban siniflar.

Ajanlar ``state``'in tamamini gorur (dagitim dahil). Eksik bilgiye saygi
duymak ajanin sorumlulugundadir:

* ``MinimaxAgent`` bilerek tum kartlari kullanir (mukemmel bilgi ust siniri).
* ``MCTSAgent`` yalnizca ``game.consistent_deals`` ile ornekler.
* ``HeuristicAgent`` / ``RandomAgent`` yalnizca kendi kartina ve public
  kartlara bakar.

Bu ayrim, "eksik bilgi oyununda mukemmel bilgi algoritmasi neden calismaz?"
sorusunu olcerek gostermemizi saglar.
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod

from poker.core.actions import Action
from poker.core.engine import LimitPokerState


class BaseAgent(ABC):
    """Tum ajanlarin ortak arayuzu."""

    key: str = "base"
    label_tr: str = "Temel Ajan"
    description_tr: str = ""

    @abstractmethod
    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        """Duruma gore yasal bir aksiyon secer."""

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        """Secilen aksiyonun Turkce gerekcesi (ogretici katman icin)."""
        return ""

    def reset(self) -> None:  # pragma: no cover - durum tutan ajanlar icin
        """Eller arasi ogrenilen durumu sifirlar (varsa)."""

    def _choose_legal(
        self, state: LimitPokerState, player: int, rng: random.Random
    ) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        return legal[rng.randrange(len(legal))]
