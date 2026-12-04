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


def _best_response_value(
    game: LimitPoker, policy_fn: PolicyFn, responding_player: int
) -> float:
    """Perfect-recall best response against a fixed behavioral policy."""
    deals = game.enumerate_deals()
    groups: dict[str, list[tuple[LimitPokerState, float]]] = {}

    def collect(state: LimitPokerState, reach: float) -> None:
        if state.is_terminal:
            return
        player = state.current_player()
        actions = state.legal_actions()
        if player == responding_player:
            groups.setdefault(state.information_set(player), []).append((state, reach))
            for action in actions:
                collect(state.apply(action), reach)
            return

        distribution = policy_fn(state, player)
        for action in actions:
            probability = distribution.get(action, 0.0)
            if probability > 0.0:
                collect(state.apply(action), reach * probability)

    chance_weight = 1.0 / len(deals)
    for deal in deals:
        collect(game.state_from_deal(deal), chance_weight)

    best_response: dict[str, Action] = {}
    ordered_groups = sorted(
        groups.items(),
        key=lambda item: len(item[1][0][0].history),
        reverse=True,
    )

    for key, occurrences in ordered_groups:
        actions = occurrences[0][0].legal_actions()

        def value(state: LimitPokerState) -> float:
            if state.is_terminal:
                return state.returns()[responding_player]
            player = state.current_player()
            legal = state.legal_actions()
            if player == responding_player:
                selected = best_response.get(state.information_set(player))
                if selected is None:
                    raise RuntimeError("best-response bilgi kumesi sirasi gecersiz")
                return value(state.apply(selected))
            distribution = policy_fn(state, player)
            return sum(
                distribution.get(action, 0.0) * value(state.apply(action))
                for action in legal
                if distribution.get(action, 0.0) > 0.0
            )

        action_values = {
            action: sum(weight * value(state.apply(action)) for state, weight in occurrences)
            for action in actions
        }
        best_response[key] = max(action_values, key=action_values.get)

    def response_policy(state: LimitPokerState, player: int) -> dict[Action, float]:
        if player != responding_player:
            return policy_fn(state, player)
        action = best_response[state.information_set(player)]
        return {candidate: float(candidate == action) for candidate in state.legal_actions()}

    return profile_value(game, response_policy)[responding_player]


def profile_exploitability(game: LimitPoker, policy_fn: PolicyFn) -> float:
    """Exact NashConv for an enumerable two-player zero-sum game."""
    if not game.enumerable:
        raise ValueError("exploitability yalnizca numaralandirilabilir oyunlarda hesaplanir")
    response_0 = _best_response_value(game, policy_fn, responding_player=0)
    response_1 = _best_response_value(game, policy_fn, responding_player=1)
    return response_0 + response_1


def average(values: Iterable[float]) -> float:
    seq = list(values)
    return mean(seq)
