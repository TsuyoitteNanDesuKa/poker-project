"""Poker aksiyonlari.

Limit poker'de aksiyon kumesi kucuktur: FOLD, CHECK, CALL, BET, RAISE.
``amount`` alani aksiyonla birlikte odenen fiş miktaridir (gorunum ve
aciklamalar icin kullanilir; dogruluk kurali motor tarafindan hesaplanir).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ActionKind(str, Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"


LABELS_TR = {
    ActionKind.FOLD: "\u00c7ekil",
    ActionKind.CHECK: "Pas",
    ActionKind.CALL: "G\u00f6r",
    ActionKind.BET: "Bahis",
    ActionKind.RAISE: "Y\u00fckselt",
}

# Bilgi kumesi anahtarlari icin tek karakterlik kodlar.
CODES = {
    ActionKind.FOLD: "f",
    ActionKind.CHECK: "x",
    ActionKind.CALL: "c",
    ActionKind.BET: "b",
    ActionKind.RAISE: "r",
}


@dataclass(frozen=True)
class Action:
    """Tek bir oyuncu aksiyonu."""

    kind: ActionKind
    amount: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ActionKind):
            raise TypeError("kind bir ActionKind uyesi olmalidir")
        if self.amount < 0:
            raise ValueError("amount negatif olamaz")

    @property
    def code(self) -> str:
        return CODES[self.kind]

    @property
    def label_tr(self) -> str:
        base = LABELS_TR[self.kind]
        if self.kind in (ActionKind.CALL, ActionKind.BET, ActionKind.RAISE) and self.amount:
            return f"{base} ({self.amount})"
        return base

    def __str__(self) -> str:  # pragma: no cover - gorunum
        return self.label_tr

    @classmethod
    def fold(cls) -> "Action":
        return cls(ActionKind.FOLD)

    @classmethod
    def check(cls) -> "Action":
        return cls(ActionKind.CHECK)

    @classmethod
    def call(cls, amount: int) -> "Action":
        return cls(ActionKind.CALL, amount)

    @classmethod
    def bet(cls, amount: int) -> "Action":
        return cls(ActionKind.BET, amount)

    @classmethod
    def raise_to(cls, amount: int) -> "Action":
        return cls(ActionKind.RAISE, amount)
