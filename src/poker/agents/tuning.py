"""Online parametre ayarlama (adaptif strateji).

Tasarim ilkesi: **sahte adaptasyon yok.** Bir ajan ancak gercekten ayarlanabilir
bir parametreye (knob) sahipse "adaptif" olur:

    RandomAgent    -> bahis egilimi (bet_bias)         [ayarlanabilir]
    HeuristicAgent -> orta el saldirganligi/cagri esigi [ayarlanabilir]
    EquityAgent    -> bahis esigi, yukseltme marji      [ayarlanabilir]
    MCTS/IS-MCTS   -> kesif sabiti                     [ayarlanabilir]
    MinimaxAgent   -> yok (deterministik optimum)       [ADAPTE OLAMAZ]
    CFRAgent       -> yok (denge zaten hedef)          [ADAPTE OLAMAZ]

Yontem: **(1+1) tepe tirmanisi + adim sondurme (annealing) + anlamlilik kapisi**.

* Ajan her elde kendi net kazancini (fiş) gozlemler.
* ``window`` el biriktiginde ortalama skor hesaplanir.
* Skor farki **gurultuden ayirt edilemiyorsa** (``|fark| < z * SE``) yon
  degistirilmez; ayni yonde kesfe devam edilir. Boylece tek bir sansli/sanssiz
  pencere ajani yanlis yone itemez.
* Fark anlamliysa: iyilesme -> ayni yon; kotulesme -> yon cevir + adimi kucult.
* Deger sinirlara dayanirsa yon otomatik cevrilir.

Neden anlamlilik kapisi? Poker elleri cok gurultuludur (tek el sd ~ 1.4 fiş);
8 elik pencerenin standart hatasi ~0.34 fiş iken bir parametrenin gercek etkisi
cogu zaman bunun altindadir. Kapi olmadan tepe tirmanisi *rastgele yuruyus*e
doner. Kapi, "ogrenme" yerine "sans" ogrenilmesini engeller.

Bu yontem aciklanabilir, test edilebilir ve herhangi bir ogrenme kutuphanesi
gerektirmez. Yakinsamayi garanti etmez; *kesif* amaclidir ve iz kaydi tutulur.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

DEFAULT_WINDOW = 8
DEFAULT_DECAY = 0.85
DEFAULT_Z = 1.0  # anlamlilik kapisi: fark >= Z * standart hata


@dataclass
class Adaptation:
    """Tek bir parametre degisikliginin kaydi (izlenebilirlik icin)."""

    knob: str
    old: float
    new: float
    hands: int
    reason: str

    def as_dict(self) -> dict:
        return {
            "knob": self.knob,
            "old": round(self.old, 3),
            "new": round(self.new, 3),
            "hands": self.hands,
            "reason": self.reason,
        }


@dataclass
class Knob:
    """Sinirli, adimli ayarlanabilir parametre."""

    name: str
    value: float
    low: float
    high: float
    step: float
    min_step: float = 0.01
    integer: bool = False
    direction: float = 1.0
    last_score: float | None = None

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError(f"{self.name}: low > high")
        if not self.low <= self.value <= self.high:
            raise ValueError(f"{self.name}: baslangic degeri sinirlarin disinda")
        if self.step <= 0:
            raise ValueError(f"{self.name}: step pozitif olmali")

    def clamp(self, value: float) -> float:
        bounded = max(self.low, min(self.high, value))
        return float(round(bounded)) if self.integer else bounded

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "value": round(self.value, 3),
            "low": self.low,
            "high": self.high,
            "integer": self.integer,
        }


class Tuner:
    """Bir ajanin parametrelerini gozlenen sonuca gore ayarlar."""

    def __init__(
        self,
        knobs: dict[str, Knob],
        apply_fn: Callable[[dict[str, float]], None],
        window: int = DEFAULT_WINDOW,
        decay: float = DEFAULT_DECAY,
        z: float = DEFAULT_Z,
    ) -> None:
        if not knobs:
            raise ValueError("en az bir knob gerekli")
        if window < 1:
            raise ValueError("window pozitif olmali")
        if not 0.0 < decay < 1.0:
            raise ValueError("decay 0..1 araliginda olmali")
        if z < 0.0:
            raise ValueError("z negatif olamaz")
        self.knobs = knobs
        self.apply_fn = apply_fn
        self.window = window
        self.decay = decay
        self.z = z
        self._buffer: list[float] = []
        self._hands = 0
        self._last_se: float | None = None
        self._applied = False

    # -- sorgular -------------------------------------------------------
    @property
    def hands_observed(self) -> int:
        return self._hands

    def snapshot(self) -> dict[str, float]:
        return {name: knob.value for name, knob in self.knobs.items()}

    def describe(self) -> dict:
        return {name: knob.as_dict() for name, knob in self.knobs.items()}

    def persistence_state(self) -> dict:
        return {
            "knobs": {name: asdict(knob) for name, knob in self.knobs.items()},
            "window": self.window,
            "decay": self.decay,
            "z": self.z,
            "buffer": list(self._buffer),
            "hands": self._hands,
            "last_se": self._last_se,
            "applied": self._applied,
        }

    def restore_persistence_state(self, data: dict) -> None:
        if set(data["knobs"]) != set(self.knobs):
            raise ValueError("Persisted tuner parameters do not match the agent")
        self.knobs = {name: Knob(**values) for name, values in data["knobs"].items()}
        self.window = data["window"]
        self.decay = data["decay"]
        self.z = data["z"]
        self._buffer = list(data["buffer"])
        self._hands = data["hands"]
        self._last_se = data["last_se"]
        self._applied = data["applied"]
        if self._applied:
            self.apply_fn(self.snapshot())

    # -- ana dongu ------------------------------------------------------
    def observe(self, value: float) -> list[Adaptation]:
        """Bir elin net sonucunu besler; pencere dolduysa parametreleri gunceller."""
        self._buffer.append(float(value))
        self._hands += 1
        if len(self._buffer) < self.window:
            return []

        score = statistics.fmean(self._buffer)
        # Penceredeki standart hata: farkin gurultuden ayirt edilip edilemeyecegi.
        spread = statistics.stdev(self._buffer) if len(self._buffer) > 1 else 0.0
        self._last_se = spread / math.sqrt(len(self._buffer))
        self._buffer.clear()

        changes: list[Adaptation] = []
        for knob in self.knobs.values():
            old = knob.value
            reason = self._step(knob, score)
            if knob.value != old:
                changes.append(Adaptation(knob.name, old, knob.value, self._hands, reason))
            knob.last_score = score

        if changes:
            self.apply_fn(self.snapshot())
            self._applied = True
        return changes

    def _step(self, knob: Knob, score: float) -> str:
        """Tek bir knob icin tepe tirmanisi adimi atar; gerekceyi dondurur.

        Anlamlilik kapisi: skor dususu ``z * standart hata``dan kucukse bu
        gurultu sayilir; yon cevrilmez (tek kotu pencere ajani yanlis yone itemez).
        """
        old = knob.value
        threshold = self.z * (self._last_se or 0.0)

        if knob.last_score is None:
            reason = "initial adjustment: explore the space"
            new = knob.clamp(old + knob.direction * knob.step)
        elif score >= knob.last_score:
            reason = "improvement: continue in the same direction"
            new = knob.clamp(old + knob.direction * knob.step)
        elif knob.last_score - score < threshold:
            reason = (
                f"decline within noise ({knob.last_score - score:.2f} < {threshold:.2f}): "
                "direction retained"
            )
            new = knob.clamp(old + knob.direction * knob.step)
        else:
            knob.direction *= -1.0
            knob.step = max(knob.min_step, knob.step * self.decay)
            reason = f"significant decline: reverse direction, step {knob.step:.3f}"
            new = knob.clamp(old + knob.direction * knob.step)

        if new == old:
            # Sinirda kaldi: yonu cevir ve tekrar dene.
            knob.direction *= -1.0
            new = knob.clamp(old + knob.direction * knob.step)
            if new != old:
                reason = "at boundary: direction reversed"

        knob.value = new
        return reason


# ---------------------------------------------------------------------
# Ajanlara knob baglama
# ---------------------------------------------------------------------
def bind_tuner(agent) -> Tuner | None:
    """Ajana uygun Tuner'i kurar; ajan ayarlanabilir degilse ``None`` doner.

    Fonksiyon ici importlar dairesel bagimliligi onler.
    """
    from poker.agents.equity_agent import EquityAgent
    from poker.agents.heuristic import HeuristicAgent, HeuristicProfile
    from poker.agents.ismcts import InformationSetMCTSAgent
    from poker.agents.mcts import MCTSAgent
    from poker.agents.random_agent import RandomAgent

    if isinstance(agent, HeuristicAgent):
        initial = agent.profile
        mid_aggression = initial.aggression[1]
        mid_call = initial.call[1]

        def apply(values: dict[str, float]) -> None:
            aggression_delta = values["aggression"] - mid_aggression
            call_delta = values["tightness"] - mid_call
            agent.profile = HeuristicProfile(
                aggression=tuple(
                    max(0.0, min(1.0, value + aggression_delta))
                    for value in initial.aggression
                ),
                call=tuple(
                    max(0.0, min(1.0, value + call_delta))
                    for value in initial.call
                ),
                raise_pair=initial.raise_pair,
            )

        return Tuner(
            {
                "aggression": Knob("aggression", mid_aggression, 0.02, 1.0, 0.15),
                "tightness": Knob("tightness", mid_call, 0.0, 1.0, 0.15),
            },
            apply,
        )

    if isinstance(agent, EquityAgent):
        def apply(values: dict[str, float]) -> None:
            agent.bet_threshold = values["bet_threshold"]
            agent.raise_margin = values["raise_margin"]

        return Tuner(
            {
                "bet_threshold": Knob(
                    "bet_threshold", agent.bet_threshold, 0.35, 0.95, 0.08
                ),
                "raise_margin": Knob("raise_margin", agent.raise_margin, 0.0, 0.6, 0.1),
            },
            apply,
        )

    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        # Yalnizca STRATEJI parametresi (kesif sabiti) ayarlanir. ``iterations``
        # bir hesaplama BUTCESIDIR: butceyi dusurmek ajani sadece zayiflatir,
        # artirmak ise her zaman yardim eder; ikisi de "strateji ogrenme"
        # degildir ve adaptasyonun etkisini butce etkisiyle karistirirdi.
        def apply(values: dict[str, float]) -> None:
            agent.exploration = values["exploration"]

        return Tuner(
            {"exploration": Knob("exploration", agent.exploration, 0.4, 2.5, 0.3)},
            apply,
        )

    if isinstance(agent, RandomAgent):
        start = agent.bet_bias if agent.bet_bias is not None else 0.35
        agent.bet_bias = start

        def apply(values: dict[str, float]) -> None:
            agent.bet_bias = values["bet_bias"]

        return Tuner(
            {"bet_bias": Knob("bet_bias", start, 0.0, 1.0, 0.2)},
            apply,
        )

    # MinimaxAgent, CFRAgent ve bilinmeyen ajanlar: ayarlanabilir parametre yok.
    return None


TUNABLE_KEYS = {
    "random", "heuristic", "tight_passive", "loose_aggressive",
    "opponent_model", "equity", "mcts", "ismcts",
}
FIXED_KEYS = {"minimax", "cfr"}


def is_tunable_key(key: str) -> bool:
    return key in TUNABLE_KEYS


__all__ = [
    "Adaptation",
    "Knob",
    "Tuner",
    "bind_tuner",
    "is_tunable_key",
    "TUNABLE_KEYS",
    "FIXED_KEYS",
]
