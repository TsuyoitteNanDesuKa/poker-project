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
    label_tr: str = "Base Agent"
    description_tr: str = ""
    learns_online: bool = False

    @abstractmethod
    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        """Duruma gore yasal bir aksiyon secer."""

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        """Return a rationale for the selected action for the coaching UI."""
        return ""

    def reset(self) -> None:  # pragma: no cover - durum tutan ajanlar icin
        """Eller arasi ogrenilen durumu sifirlar (varsa)."""

    def set_opponent(self, opponent_key: str) -> None:
        """Aktif rakibi belirtir; rakip profili tutan ajanlar bunu kullanabilir."""

    def observe_opponent_action(self, action: Action, opponent_key: str) -> None:
        """Rakibin tamamladigi aksiyonu bildirir (durum tutan ajanlar icin)."""

    def observe_result(self, value: float) -> None:
        """El sonundaki net getiriyi bildirir (ogrenen ajanlar icin)."""

    def set_adaptive(self, enabled: bool) -> None:
        """Simulasyonda ajanin kendi online ogrenmesini acip kapatir."""

    def learning_summary(self) -> dict:
        """Online ogrenme durumunun raporlanabilir ozeti."""
        return {}

    def persistence_state(self) -> dict:
        """Return mutable agent state needed to resume a human session."""
        return {}

    def restore_persistence_state(self, data: dict) -> None:
        if data:
            raise ValueError(f"Unexpected persisted state for agent {self.key}")

    def _choose_legal(
        self, state: LimitPokerState, player: int, rng: random.Random
    ) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        return legal[rng.randrange(len(legal))]
