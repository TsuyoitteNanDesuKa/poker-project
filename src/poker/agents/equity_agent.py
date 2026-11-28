"""Equity (pot odds) ajani.

Poker ogretiminde ilk ogrenilmesi gereken sayisal kavram: **pot odds**.
"Gormek icin X odeyecegim; kazanma sansim %Y ise bu karl? mi?" sorusunun
cevabi dogrudan bir esik karari verir:

    equity > pot odds  -> gormek karlidir
    equity < pot odds  -> gormek kayiplidir

Bu ajan tam olarak bunu yapar. Kart okumaz, rakibi modellemez; yalnizca
kazanma olasiligini Monte Carlo ile tahmin eder. Bu yuzden **aciklanabilir**
ve **her varyantta calisir** (Kuhn, Leduc, Texas Hold'em).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from poker.agents.base import BaseAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState
from poker.core.equity import estimate_equity


@dataclass
class EquityAgent(BaseAgent):
    key = "equity"
    label_tr = "Equity (Pot Odds)"
    description_tr = (
        "Monte Carlo ile kazanma sansini tahmin eder ve pot odds ile karsilastirir. "
        "Kolay aciklanir; her varyantta calisir."
    )
    samples: int = 80
    raise_margin: float = 0.25  # pot odds'un bu kadar uzerindeyse yukselt
    bet_threshold: float = 0.60  # bahis yokken bahis acma esigi

    def _rng(self, rng: random.Random) -> random.Random:
        return random.Random(rng.randrange(1 << 30))

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")
        if len(legal) == 1:
            return legal[0]

        equity = estimate_equity(state, player, samples=self.samples, seed=rng.randrange(1 << 30))
        to_call = state.to_call
        pot_odds = to_call / (state.pot + to_call) if to_call else 0.0

        raises = [a for a in legal if a.kind is ActionKind.RAISE]
        calls = [a for a in legal if a.kind is ActionKind.CALL]
        bets = [a for a in legal if a.kind is ActionKind.BET]
        checks = [a for a in legal if a.kind is ActionKind.CHECK]
        folds = [a for a in legal if a.kind is ActionKind.FOLD]

        if to_call > 0:
            if equity >= pot_odds + self.raise_margin and raises:
                return raises[0]
            if equity > pot_odds and calls:
                return calls[0]
            if folds:
                return folds[0]
            return calls[0]

        # Ortada bahis yok: guclu elle bahis, aksi halde pas.
        if equity >= self.bet_threshold and bets:
            return bets[0]
        if checks:
            return checks[0]
        if bets:
            return bets[0]
        return legal[0]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        equity = estimate_equity(state, player, samples=self.samples, seed=0)
        to_call = state.to_call
        if to_call:
            pot_odds = to_call / (state.pot + to_call)
            return (
                f"Kazanma sansi ~%{equity * 100:.0f}, pot odds ~%{pot_odds * 100:.0f}. "
                f"Esik karsilastirmasi '{action.kind.value}' hamlesini secti."
            )
        return (
            f"Kazanma sansi ~%{equity * 100:.0f}; bahis yokken esik "
            f"%{self.bet_threshold * 100:.0f} oldugu icin '{action.kind.value}' secildi."
        )
