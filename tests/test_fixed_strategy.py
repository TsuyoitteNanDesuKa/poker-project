import copy
import random

import pytest

from poker.agents.fixed_strategy import FixedStrategyAgent, STRATEGY_KEYS
from poker.core.actions import ActionKind
from poker.core.engine import Deal
from poker.core.games import HOLDEM
from poker.match.experiment import create_plan
from poker.match.fixed_strategy import compare_fixed_strategy, run_fixed_strategy
from poker.match.runner import play_hand
from tests.helpers import holdem_street_states


@pytest.mark.parametrize("policy", STRATEGY_KEYS)
def test_fixed_strategy_agents_choose_legal_actions_on_every_street(policy):
    agent = FixedStrategyAgent(policy)
    for seed, state in enumerate(holdem_street_states()):
        player = state.current_player()
        action = agent.act(state, player, random.Random(seed))
        assert action in state.legal_actions()


@pytest.mark.parametrize("policy", STRATEGY_KEYS)
def test_fixed_strategy_completes_hands_and_preserves_zero_sum_returns(policy):
    agents = tuple(FixedStrategyAgent(policy) for _ in range(4))
    for seed in range(4):
        state, record = play_hand(
            HOLDEM,
            agents,
            random.Random(seed),
            button=seed,
            agent_rngs=tuple(random.Random(seed * 10 + seat) for seat in range(4)),
        )
        assert state.is_terminal
        assert sum(record.returns) == pytest.approx(0.0)
        assert record.actions


@pytest.mark.parametrize("policy", STRATEGY_KEYS)
def test_fixed_strategy_ignores_opponent_hole_cards_and_unrevealed_board(policy):
    state = holdem_street_states()[2]
    player = state.current_player()
    visible = set(state.hole_cards(player) + state.revealed_public_cards)
    remaining = iter(card for card in reversed(state.rules.deck) if card not in visible)
    private = list(state.deal.private)
    for seat in range(state.rules.num_players):
        if seat != player:
            private[seat * 2 : seat * 2 + 2] = [next(remaining), next(remaining)]
    public = state.revealed_public_cards + tuple(
        next(remaining)
        for _ in range(state.rules.public_cards - len(state.revealed_public_cards))
    )
    deal = Deal(tuple(private), public, 2, 4, state.deal.button)
    changed = HOLDEM.state_from_deal(deal, state.history)

    left = FixedStrategyAgent(policy).act(state, player, random.Random(44))
    right = FixedStrategyAgent(policy).act(changed, player, random.Random(44))

    assert changed.deal != state.deal
    assert left == right


def test_bluffer_attacks_when_legal_and_calling_station_never_raises():
    state = HOLDEM.initial_state(random.Random(31), button=0)
    bluffer = FixedStrategyAgent("fixed_bluffer")
    legal = state.legal_actions()
    assert any(action.kind in (ActionKind.BET, ActionKind.RAISE) for action in legal)
    action = bluffer.act(state, state.current_player(), random.Random(1))
    assert action.kind in (ActionKind.BET, ActionKind.RAISE)

    station = FixedStrategyAgent("fixed_calling_station")
    for seed in range(10):
        action = station.act(state, state.current_player(), random.Random(seed))
        if any(candidate.kind is ActionKind.CALL for candidate in legal):
            assert action.kind is ActionKind.CALL
        elif any(candidate.kind is ActionKind.CHECK for candidate in legal):
            assert action.kind is ActionKind.CHECK
        assert action.kind not in (ActionKind.BET, ActionKind.RAISE)


def test_fixed_policy_rejects_adaptation_and_ignores_rewards():
    agent = FixedStrategyAgent("fixed_lag")
    before = agent.persistence_state()
    with pytest.raises(ValueError, match="cannot be adaptive"):
        agent.set_adaptive(True)
    agent.observe_result(-1000.0)
    agent.observe_opponent_action(HOLDEM.initial_state(random.Random(1)).legal_actions()[0], "table")
    assert agent.persistence_state() == before


def test_fixed_policy_runner_pairs_deals_and_reports_behavior_without_hidden_cards():
    plan = create_plan(
        [1001, 1002],
        [2001, 2002],
        96,
        [["random", "heuristic", "tight_passive"]],
    )
    baseline = run_fixed_strategy(
        plan, "development", "heuristic", None, "without fixed opponent",
        capture_decisions=3,
    )
    repeated = run_fixed_strategy(
        plan, "development", "heuristic", None, "repeat",
        capture_decisions=3,
    )
    treatment = run_fixed_strategy(
        plan, "development", "heuristic", "fixed_bluffer", "with bluffer",
        capture_decisions=3,
    )
    report = compare_fixed_strategy(baseline, treatment)

    assert report["acceptance"] == "insufficient"
    assert report["fixed_strategy"] == "fixed_bluffer"
    assert report["overall"]["ci95"][0] <= report["overall"]["mean_difference"]
    assert report["overall"]["mean_difference"] <= report["overall"]["ci95"][1]
    for first, second in zip(baseline["runs"], repeated["runs"], strict=True):
        assert first["trace_sha256"] == second["trace_sha256"]
        assert first["target_action_counts"] == second["target_action_counts"]
        assert first["target_net"] == second["target_net"]
    for run in treatment["runs"]:
        assert run["target_decisions"] == sum(run["target_action_counts"].values())
        assert run["fixed_action_counts"]
        assert run["role_seat_counts"] == [[24] * 4] * 4
        assert run["role_button_counts"] == [[24] * 4] * 4
        assert all(
            all(card is None for card in hand)
            for decision in run["decisions"]
            for seat, hand in enumerate(decision["state"]["private"])
            if seat != decision["player"]
        )
        assert all(
            sum(counts.values()) > 0
            for counts in run["target_action_by_street"].values()
        )
        assert report["target_action_by_strength_with_policy"]
        assert report["fixed_opponent_action_by_street"]


def test_fixed_strategy_comparison_rejects_incompatible_plan_or_missing_runs():
    plan = create_plan([3001, 3002], [4001, 4002], 96, [["random", "heuristic", "tight_passive"]])
    baseline = run_fixed_strategy(plan, "development", "heuristic", None, "base")
    treatment = run_fixed_strategy(
        plan, "development", "heuristic", "fixed_nit", "nit"
    )
    changed = copy.deepcopy(treatment)
    changed["plan_sha256"] = "different"
    with pytest.raises(ValueError, match="plan_sha256"):
        compare_fixed_strategy(baseline, changed)
    changed = copy.deepcopy(treatment)
    changed["source"]["commit"] = "different"
    with pytest.raises(ValueError, match="source"):
        compare_fixed_strategy(baseline, changed)
    changed = copy.deepcopy(treatment)
    changed["runs"].pop()
    with pytest.raises(ValueError, match="missing or duplicate"):
        compare_fixed_strategy(baseline, changed)


def test_adaptive_target_reports_pre_update_and_post_update_windows():
    plan = create_plan(
        [5001, 5002],
        [6001, 6002],
        96,
        [["random", "heuristic", "tight_passive"]],
    )
    baseline = run_fixed_strategy(
        plan,
        "development",
        "heuristic",
        None,
        "adaptive baseline",
        adaptive_target=True,
        adapt_window=8,
    )
    treatment = run_fixed_strategy(
        plan,
        "development",
        "heuristic",
        "fixed_calling_station",
        "adaptive calling station",
        adaptive_target=True,
        adapt_window=8,
    )
    report = compare_fixed_strategy(baseline, treatment)

    for result in (baseline, treatment):
        for run in result["runs"]:
            adaptation = run["target_adaptation"]
            assert adaptation["hands_observed"] == 96
            assert adaptation["phases"]["pre_update"]["hands"] == 8
            assert adaptation["phases"]["after_first_update"]["hands"] == 88
    assert report["target_adaptation_without_policy"]["phases"]["pre_update"]["hands"] == 16
    assert report["target_adaptation_with_policy"]["phases"]["after_first_update"]["hands"] == 176
