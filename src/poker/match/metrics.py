"""Olcum yardimcilari: orneklem istatistigi ve kesin profil degeri.

ISTQB AI testing baglaminda burada iki tur olcum var:

1. **Istatistiksel olcum**: Ajanlar arasi fark gercek mi, yoksa sans mi?
   95% guven araligi (confidence interval) ile karar veririz.
2. **Kesin olcum**: CFR gibi deterministik politikalarda tum oyun agaci
   dolasilarak beklenen deger (expected value) tam olarak hesaplanir.
   Kuhn icin bilinen oyun degeri -1/18'dir; bu bir *test oracle* gorevi gorur.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Iterable, Sequence

from poker.core.actions import Action
from poker.core.engine import LimitPoker, LimitPokerState

Z_95 = 1.959963984540054


def mean(values: Sequence[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def stdev(values: Sequence[float]) -> float:
    return statistics.stdev(values) if len(values) > 1 else 0.0


def confidence_interval_95(values: Sequence[float]) -> tuple[float, float]:
    """Ortalamanin %95 guven araligi (normal yaklasim)."""
    if len(values) < 2:
        return (mean(values), mean(values))
    half = Z_95 * stdev(values) / math.sqrt(len(values))
    center = mean(values)
    return (center - half, center + half)


def is_significant(values: Sequence[float], null: float = 0.0) -> bool:
    """Guven araligi ``null`` degerini icermiyorsa fark istatistiksel olarak anlamlidir."""
    low, high = confidence_interval_95(values)
    return low > null or high < null


PolicyFn = Callable[[LimitPokerState, int], dict[Action, float]]


def profile_value(game: LimitPoker, policy_fn: PolicyFn) -> tuple[float, float]:
    """Bir karma strateji profilinin kesin beklenen degerini hesaplar.

    Tum dagitimlar ve tum dallar dolasilir; rastgelelik yoktur. CFR ajaninin
    dengeye yakinsadigini dogrulamak icin *test oracle* olarak kullanilir.
    """
    deals = game.enumerate_deals()

    def expected(state: LimitPokerState) -> tuple[float, float]:
        if state.is_terminal:
            return state.returns()
        player = state.current_player()
        distribution = policy_fn(state, player)
        total = [0.0, 0.0]
        for action, probability in distribution.items():
            if probability <= 0.0:
                continue
            sub = expected(state.apply(action))
            total[0] += probability * sub[0]
            total[1] += probability * sub[1]
        return (total[0], total[1])

    acc = [0.0, 0.0]
    for deal in deals:
        value = expected(game.state_from_deal(deal))
        acc[0] += value[0]
        acc[1] += value[1]
    n = len(deals)
    return (acc[0] / n, acc[1] / n)


def average(values: Iterable[float]) -> float:
    seq = list(values)
    return mean(seq)
