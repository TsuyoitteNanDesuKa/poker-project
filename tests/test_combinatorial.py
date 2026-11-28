"""Kombinatoryal testler (ISTQB AI Testing).

Iki teknik uygulanir:

1. **Karar tablosu**: Yasal aksiyon kumesi, (borc, yukseltme sayaci) ikilisine
   gore beklenen kumeyle karsilastirilir. Tum erisilebilir kombinasyonlar
   agac dolasimiyla toplanir; tablonun her satiri en az bir kez kapsanir.
2. **Ikili (pairwise) kapsama**: Kural tabanli ajanin esik parametreleri
   ikili kombinasyonlarla denenir; her kosu icin degismezler dogrulanir.
"""

from __future__ import annotations

import itertools
import random

import pytest

from poker.agents.heuristic import HeuristicAgent, HeuristicProfile
from poker.core.actions import ActionKind
from poker.core.games import KUHN, LEDUC
from poker.match.runner import play_match
from tests.helpers import iter_tree, kuhn_deal, leduc_deal


# --- 1) karar tablosu ----------------------------------------------------
def _decision_signature(state) -> str:
    """(borc var mi, yukseltme hakki var mi) -> beklenen yasal aksiyon imzasi."""
    has_debt = state.to_call > 0
    player = state.current_player()
    aggressive = state.progress.aggressive if not state.is_terminal else 0
    can_raise = aggressive <= state.rules.max_raises_per_round
    if not has_debt:
        return "no-debt"
    return "debt-raise-ok" if can_raise else "debt-raise-capped"


EXPECTED_KINDS = {
    "no-debt": {ActionKind.CHECK, ActionKind.BET},
    "debt-raise-ok": {ActionKind.FOLD, ActionKind.CALL, ActionKind.RAISE},
    "debt-raise-capped": {ActionKind.FOLD, ActionKind.CALL},
}


def test_decision_table_is_respected_on_every_reachable_state():
    covered: dict[str, int] = {}
    for deal in LEDUC.enumerate_deals()[:30]:
        for state in iter_tree(LEDUC.state_from_deal(deal)):
            if state.is_terminal:
                continue
            signature = _decision_signature(state)
            covered[signature] = covered.get(signature, 0) + 1
            actual = {action.kind for action in state.legal_actions()}
            assert actual == EXPECTED_KINDS[signature], (signature, actual)

    # Karar tablosunun her satiri gercekten kapsandi mi?
    assert set(covered) == set(EXPECTED_KINDS)


def test_kuhn_decision_table_never_offers_raise():
    for deal in KUHN.enumerate_deals():
        for state in iter_tree(KUHN.state_from_deal(deal)):
            if state.is_terminal:
                continue
            kinds = {action.kind for action in state.legal_actions()}
            assert ActionKind.RAISE not in kinds


# --- 2) pairwise kapsama -------------------------------------------------
AGGRESSION_LEVELS = (0.0, 0.5, 1.0)
CALL_LEVELS = (0.0, 0.5, 1.0)


def _pairwise_combinations():
    """3x3 tam kartezyen carpim yerine ikili kapsama saglayan minimal kume.

    3x3 icin tam carpim zaten kucuktur; yine de kapsama kanitlanir:
    her (aggression, call) cifti en az bir profilde birlikte bulunur.
    """
    combos = [(a, c) for a in AGGRESSION_LEVELS for c in CALL_LEVELS]
    covered_pairs = {(a, c) for a, c in combos}
    assert covered_pairs == set(itertools.product(AGGRESSION_LEVELS, CALL_LEVELS))
    return combos


@pytest.mark.parametrize(("aggression", "call"), _pairwise_combinations())
def test_pairwise_profiles_produce_valid_zero_sum_matches(aggression, call):
    profile = HeuristicProfile(
        aggression=(aggression, aggression, aggression),
        call=(call, call, call),
    )
    agent = HeuristicAgent(profile=profile)
    report = play_match(
        LEDUC, agent, HeuristicAgent(), hands=12, seed=hash((aggression, call)) % 10_000
    )
    assert report.ev["a"] + report.ev["b"] == pytest.approx(0.0)
    total = report.wins["a"] + report.losses["a"] + report.pushes["a"]
    assert total == 12


def test_parameter_change_has_an_effect_on_behaviour():
    """Tum kombinasyonlar ayni davranisi vermemeli (testin gucunu gosterir)."""
    signatures = set()
    for aggression, call in itertools.product(AGGRESSION_LEVELS, CALL_LEVELS):
        agent = HeuristicAgent(
            profile=HeuristicProfile(
                aggression=(aggression, aggression, aggression),
                call=(call, call, call),
            )
        )
        rng = random.Random(2024)
        actions = []
        for _ in range(20):
            state = KUHN.state_from_deal(kuhn_deal(12, 11))
            actions.append(agent.act(state, 0, rng).kind)
        signatures.add(tuple(actions))
    assert len(signatures) > 1


# --- 3) aksiyon dizisi kapsamasi ----------------------------------------
def test_all_action_kinds_are_exercised_across_the_tree():
    seen: set[ActionKind] = set()
    for deal in LEDUC.enumerate_deals()[:20]:
        for state in iter_tree(LEDUC.state_from_deal(deal)):
            if state.is_terminal:
                continue
            seen.update(action.kind for action in state.legal_actions())
    assert seen == {
        ActionKind.FOLD,
        ActionKind.CHECK,
        ActionKind.CALL,
        ActionKind.BET,
        ActionKind.RAISE,
    }


def test_leduc_round_shapes_are_covered():
    """Her iki turda da bahis acilip kapanabiliyor mu (durum gecis kapsami)?"""
    rounds_seen = set()
    for deal in LEDUC.enumerate_deals()[:20]:
        for state in iter_tree(LEDUC.state_from_deal(deal)):
            if not state.is_terminal:
                rounds_seen.add(state.round_index)
    assert rounds_seen == {0, 1}
