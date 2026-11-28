"""Ogretici katman: "hangi yaklasima gore hangi hamle?" sorusunu yanitlar.

Bu modul, ayni duruma farkli ajanlarin (dolayisiyla farkli yaklasimlarin)
nasil baktigini yan yana koyar ve Turkce gerekce uretir. Amac, test
muhendisligi bakisiyla **karsilastirmali olcum** yapmak:

* CFR  -> denge stratejisi (referans / "dogru cevap"a en yakin)
* MCTS -> eksik bilgiye saygi duyan arama
* Heuristic -> insan tarafindan okunabilir kural
* Minimax -> mukemmel bilgi ust siniri (adil degil, sinir gosterir)

Ayrica pot odds, el gucu ve Monte Carlo equity hesaplanir.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from poker.agents.base import BaseAgent
from poker.agents.cfr import CFRAgent, get_cfr_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.heuristic import STRENGTH_LABELS, HeuristicAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.minimax import MinimaxAgent
from poker.core.actions import Action, ActionKind
from poker.core.engine import LimitPokerState
from poker.core.equity import estimate_equity


@dataclass(frozen=True)
class ApproachView:
    """Bir yaklasimin onerisi."""

    key: str
    label: str
    recommended: str
    detail: str
    probability: float | None = None
    fair: bool = True

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "recommended": self.recommended,
            "detail": self.detail,
            "probability": self.probability,
            "fair": self.fair,
        }


@dataclass(frozen=True)
class Coaching:
    """Tek bir karar noktasi icin ogretici ozet."""

    hand: str
    hand_strength: float
    equity: float
    pot_odds: float
    pot: int
    to_call: int
    approaches: tuple[ApproachView, ...]
    advice: str

    def as_dict(self) -> dict:
        return {
            "hand": self.hand,
            "hand_strength": round(self.hand_strength, 3),
            "equity": round(self.equity, 3),
            "pot_odds": round(self.pot_odds, 3),
            "pot": self.pot,
            "to_call": self.to_call,
            "approaches": [a.as_dict() for a in self.approaches],
            "advice": self.advice,
        }


def estimate_equity(
    state: LimitPokerState, player: int, samples: int = 400, seed: int = 0
) -> float:
    """Kazanma olasiligini Monte Carlo ile tahmin eder.

    Gercek uygulama ``poker.core.equity`` icindedir; burada geriye donuk
    uyumluluk icin yeniden disa aktarilir.
    """
    from poker.core.equity import estimate_equity as _estimate

    return _estimate(state, player, samples=samples, seed=seed)


@dataclass
class Coach:
    """Karsilastirmali ogretici; ajanlari tembel olusturur."""

    mcts_iterations: int = 200
    equity_samples: int = 300
    _cfr: CFRAgent | None = field(default=None, init=False, repr=False)

    def _cfr_agent(self, state: LimitPokerState) -> CFRAgent:
        if self._cfr is None:
            iterations = 3000 if state.rules.name == "leduc" else 6000
            self._cfr = get_cfr_agent(state.game, iterations=iterations)
        return self._cfr

    def _hand_text(self, state: LimitPokerState, player: int) -> tuple[str, float]:
        heuristic = HeuristicAgent()
        strength, is_pair = heuristic.hand_strength(state, player)

        if state.rules.showdown == "five_of_seven":
            cards = " ".join(f"{c.label}{c.suit.value}" for c in state.hole_cards(player))
            board = state.revealed_public_cards
            if len(board) >= 3:
                from poker.core.hand_eval import best_five, hand_label_tr

                label = hand_label_tr(best_five([*state.hole_cards(player), *board]))
                return f"{cards} → {label}", strength
            return f"{cards} ({STRENGTH_LABELS[heuristic._bucket(strength)]} baslangic)", strength

        card = state.private_card(player)
        if is_pair:
            return f"{card.label} + {state.revealed_public_cards[0].label} (cift)", strength
        if state.rules.showdown == "pair" and not state.revealed_public_cards:
            return f"{card.label} (acik kart bekleniyor)", strength
        return f"{card.label} ({STRENGTH_LABELS[heuristic._bucket(strength)]})", strength

    def _first(self, actions: tuple[Action, ...], kind: ActionKind) -> Action | None:
        for action in actions:
            if action.kind is kind:
                return action
        return None

    def compare(self, state: LimitPokerState, player: int, seed: int = 0) -> Coaching:
        legal = state.legal_actions()
        if not legal:
            raise ValueError("terminal durumda kocluk istenemez")

        rng = random.Random(seed)
        hand_text, strength = self._hand_text(state, player)
        equity = estimate_equity(state, player, samples=self.equity_samples, seed=seed)
        to_call = state.to_call
        pot_odds = to_call / (state.pot + to_call) if to_call else 0.0

        approaches: list[ApproachView] = []
        policy: dict[Action, float] | None = None

        # 1) CFR - denge stratejisi (yalnizca numaralandirilabilir kucuk oyunlarda)
        if state.game.enumerable:
            cfr = self._cfr_agent(state)
            policy = cfr.policy(state, player)
            best_cfr = max(policy.items(), key=lambda kv: kv[1])
            dist = ", ".join(f"{a.label_tr} %{p:.0%}" for a, p in policy.items())
            approaches.append(
                ApproachView(
                    key="cfr",
                    label="CFR denge stratejisi (referans)",
                    recommended=best_cfr[0].label_tr,
                    detail=f"Denge dagilimi: {dist}. En yuksek olasilikli aksiyon secildi.",
                    probability=best_cfr[1],
                )
            )

        # 2) MCTS - eksik bilgiye saygi duyan arama
        mcts = MCTSAgent(iterations=self.mcts_iterations)
        mcts_action = mcts.act(state, player, random.Random(seed + 1))
        approaches.append(
            ApproachView(
                key="mcts",
                label="MCTS (determinizasyonlu)",
                recommended=mcts_action.label_tr,
                detail=(
                    f"{self.mcts_iterations} simulasyonda gizli kartlar orneklendi; "
                    "ortalama getirisi en yuksek hamle secildi."
                ),
            )
        )

        # 3) Equity / pot odds
        equity_agent = EquityAgent(samples=self.equity_samples)
        equity_action = equity_agent.act(state, player, random.Random(seed + 4))
        approaches.append(
            ApproachView(
                key="equity",
                label="Equity / pot odds",
                recommended=equity_action.label_tr,
                detail=equity_agent.rationale(state, player, equity_action),
            )
        )

        # 4) Kural tabanli
        heuristic = HeuristicAgent()
        heuristic_action = heuristic.act(state, player, random.Random(seed + 2))
        approaches.append(
            ApproachView(
                key="heuristic",
                label="Kural tabanli (esik degerleri)",
                recommended=heuristic_action.label_tr,
                detail=heuristic.rationale(state, player, heuristic_action),
            )
        )

        # 5) Minimax - adil olmayan ust sinir (yalnizca kucuk oyunlarda)
        if state.game.enumerable:
            minimax = MinimaxAgent()
            minimax_action = minimax.act(state, player, random.Random(seed + 3))
            approaches.append(
                ApproachView(
                    key="minimax",
                    label="Minimax (mukemmel bilgi, adil degil)",
                    recommended=minimax_action.label_tr,
                    detail=(
                        "Rakibin kartini bildigini varsayar; bu yuzden yalnizca "
                        "teorik ust siniri gosterir, gercek rakip davranisi degildir."
                    ),
                    fair=False,
                )
            )

        advice = self._advise(state, player, equity, pot_odds, to_call, policy, approaches)
        return Coaching(
            hand=hand_text,
            hand_strength=strength,
            equity=equity,
            pot_odds=pot_odds,
            pot=state.pot,
            to_call=to_call,
            approaches=tuple(approaches),
            advice=advice,
        )

    def _advise(
        self,
        state: LimitPokerState,
        player: int,
        equity: float,
        pot_odds: float,
        to_call: int,
        cfr_policy: dict[Action, float] | None,
        approaches: list[ApproachView],
    ) -> str:
        parts: list[str] = []

        if to_call > 0:
            if equity > pot_odds + 0.05:
                parts.append(
                    f"Kazanma sansin ~%{equity * 100:.0f}, pot odds ~%{pot_odds * 100:.0f}. "
                    "Bu oranla gormek matematiksel olarak karlidir."
                )
            elif equity < pot_odds - 0.05:
                parts.append(
                    f"Kazanma sansin ~%{equity * 100:.0f}, pot odds ~%{pot_odds * 100:.0f}. "
                    "Bu oranla gormek kayiplidir; cekilmek daha mantikli."
                )
            else:
                parts.append(
                    f"Kazanma sansin (~%{equity * 100:.0f}) pot odds ile (~%{pot_odds * 100:.0f}) "
                    "neredeyse ayni; karar sinirda."
                )
        else:
            parts.append(
                f"Kazanma sansin ~%{equity * 100:.0f}. Ortada bahis yok; "
                "bahis mi pas mi kararini el gucu ve rakibin egilimi belirler."
            )

        reference: str | None = None
        if cfr_policy is not None:
            reference = max(cfr_policy.items(), key=lambda kv: kv[1])[0].label_tr
            parts.append(f"Denge stratejisi bu durumda '{reference}' oneriyor.")
        else:
            reference = next((a.recommended for a in approaches if a.key == "equity"), None)
            parts.append(
                "Bu varyantta denge stratejisi (CFR) hesaplanmiyor; referans olarak "
                f"equity yaklasimi '{reference}' diyor."
            )

        disagreements = [
            a.label.split(" (")[0]
            for a in approaches
            if a.fair and a.key not in ("cfr",) and a.recommended != reference
        ]
        if disagreements:
            parts.append(
                "Farkli yaklasimlar ayni fikirde degil ("
                + ", ".join(disagreements)
                + "); bu, ogrenilecek asil noktadir: eksik bilgide 'tek dogru hamle' yoktur, "
                "dengeli bir karisim vardir."
            )
        else:
            parts.append("Adil yaklasimlar bu hamlede hemfikir.")

        return " ".join(parts)

    def explain_action(
        self, state: LimitPokerState, player: int, agent: BaseAgent, action: Action
    ) -> str:
        rationale = agent.rationale(state, player, action)
        prefix = f"{agent.label_tr} '{action.label_tr}' dedi."
        return f"{prefix} {rationale}".strip()
