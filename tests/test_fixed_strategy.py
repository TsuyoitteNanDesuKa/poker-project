import copy
import json
import random
import subprocess
import sys

import pytest

from poker.agents.fixed_strategy import FixedStrategyAgent, STRATEGY_KEYS
from poker.core.actions import ActionKind
from poker.core.engine import Deal
from poker.core.games import HOLDEM
from poker.match.experiment import create_plan
from poker.match.fixed_strategy import compare_fixed_strategy, run_fixed_strategy
from poker.match.runner import play_hand
from tests.helpers import holdem_street_states


class ScriptedRandom(random.Random):
    def __init__(self, *values):
        super().__init__(0)
        self.values = iter(values)

    def random(self):
        return next(self.values)


@pytest.fixture
def policy_states():
    facing = HOLDEM.initial_state(random.Random(31), button=0)
    capped = facing
    while any(action.kind is ActionKind.RAISE for action in capped.legal_actions()):
        capped = capped.apply(next(
            action for action in capped.legal_actions() if action.kind is ActionKind.RAISE
        ))
    return facing, holdem_street_states()[1], capped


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


def test_bluffer_attacks_when_legal_and_calling_station_never_raises(policy_states):
    bluffer = FixedStrategyAgent("fixed_bluffer")
    station = FixedStrategyAgent("fixed_calling_station")
    for state, bluffer_kind, station_kind in zip(
        policy_states,
        (ActionKind.RAISE, ActionKind.BET, ActionKind.CALL),
        (ActionKind.CALL, ActionKind.CHECK, ActionKind.CALL),
        strict=True,
    ):
        player = state.current_player()
        assert bluffer.act(state, player, random.Random(1)).kind is bluffer_kind
        assert station.act(state, player, random.Random(1)).kind is station_kind


@pytest.mark.parametrize(
    ("policy", "bucket", "expected_facing", "expected_free", "expected_capped"),
    [
        ("fixed_nit", 0, ActionKind.FOLD, ActionKind.CHECK, ActionKind.FOLD),
        ("fixed_nit", 1, ActionKind.FOLD, ActionKind.CHECK, ActionKind.FOLD),
        ("fixed_nit", 2, ActionKind.RAISE, ActionKind.BET, ActionKind.CALL),
        ("fixed_tag", 0, ActionKind.FOLD, ActionKind.CHECK, ActionKind.FOLD),
        ("fixed_tag", 1, ActionKind.CALL, ActionKind.CHECK, ActionKind.CALL),
        ("fixed_tag", 2, ActionKind.RAISE, ActionKind.BET, ActionKind.CALL),
    ],
)
def test_nit_and_tag_strength_contract(
    monkeypatch, policy_states, policy, bucket,
    expected_facing, expected_free, expected_capped,
):
    agent = FixedStrategyAgent(policy)
    monkeypatch.setattr(agent, "_strength_bucket", lambda state, player: bucket)
    for state, expected in zip(
        policy_states, (expected_facing, expected_free, expected_capped), strict=True
    ):
        assert agent.act(state, state.current_player(), random.Random(1)).kind is expected


@pytest.mark.parametrize(
    ("policy", "bucket", "aggression", "calling"),
    [
        ("fixed_lag", 0, 0.45, 0.40),
        ("fixed_lag", 1, 0.70, 0.72),
        ("fixed_lag", 2, 0.95, 0.90),
        ("fixed_loose_passive", 0, 0.0, 0.85),
        ("fixed_loose_passive", 1, 0.0, 0.92),
        ("fixed_loose_passive", 2, 0.20, 0.98),
    ],
)
def test_mixed_policy_aggression_and_call_boundaries(
    monkeypatch, policy_states, policy, bucket, aggression, calling,
):
    agent = FixedStrategyAgent(policy)
    monkeypatch.setattr(agent, "_strength_bucket", lambda state, player: bucket)
    facing, free, capped = policy_states
    if aggression > 0:
        assert agent.act(
            facing, facing.current_player(), ScriptedRandom(aggression - 0.001)
        ).kind is ActionKind.RAISE
        assert agent.act(
            free, free.current_player(), ScriptedRandom(aggression - 0.001)
        ).kind is ActionKind.BET
    else:
        assert agent.act(
            facing, facing.current_player(), ScriptedRandom(0.0, 0.0)
        ).kind is ActionKind.CALL
        assert agent.act(
            free, free.current_player(), ScriptedRandom(0.0)
        ).kind is ActionKind.CHECK
    assert agent.act(
        facing, facing.current_player(), ScriptedRandom(aggression, calling - 0.001)
    ).kind is ActionKind.CALL
    assert agent.act(
        facing, facing.current_player(), ScriptedRandom(aggression, calling)
    ).kind is ActionKind.FOLD
    assert agent.act(
        free, free.current_player(), ScriptedRandom(aggression)
    ).kind is ActionKind.CHECK
    assert agent.act(
        capped, capped.current_player(), ScriptedRandom(calling - 0.001)
    ).kind is ActionKind.CALL
    assert agent.act(
        capped, capped.current_player(), ScriptedRandom(calling)
    ).kind is ActionKind.FOLD


@pytest.mark.parametrize(
    ("ranks", "expected"),
    [
        ((2, 3), ActionKind.CALL),
        ((9, 10), ActionKind.CALL),
        ((14, 14), ActionKind.RAISE),
    ],
)
def test_loose_passive_uses_actual_hand_strength_for_aggression(ranks, expected):
    state = HOLDEM.initial_state(random.Random(31), button=0)
    player = state.current_player()
    deck = list(state.rules.deck)
    selected = []
    for rank in ranks:
        card = next(card for card in deck if card.rank == rank and card not in selected)
        selected.append(card)
    remaining = iter(card for card in deck if card not in selected)
    private = []
    for seat in range(4):
        private.extend(selected if seat == player else (next(remaining), next(remaining)))
    public = tuple(next(remaining) for _ in range(5))
    state = HOLDEM.state_from_deal(Deal(tuple(private), public, 2, 4, state.deal.button))
    assert FixedStrategyAgent("fixed_loose_passive").act(
        state, player, ScriptedRandom(0.0, 0.0)
    ).kind is expected


def test_random_policy_selects_each_legal_action_using_uniform_rng(policy_states):
    class IndexRandom(random.Random):
        def __init__(self, index):
            super().__init__(0)
            self.index = index

        def randrange(self, stop):
            assert stop == len(state.legal_actions())
            return self.index

    agent = FixedStrategyAgent("fixed_random")
    for state in policy_states:
        for index, expected in enumerate(state.legal_actions()):
            assert agent.act(state, state.current_player(), IndexRandom(index)) == expected


@pytest.mark.parametrize("policy", STRATEGY_KEYS)
def test_fixed_policy_rejects_adaptation_and_ignores_rewards(policy):
    agent = FixedStrategyAgent(policy)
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


def test_multiple_fixed_opponents_are_paired_and_reported_by_slot():
    plan = create_plan(
        [7001, 7002], [8001, 8002], 96, [["random", "heuristic", "tight_passive"]]
    )
    policies = {0: "fixed_bluffer", 2: "fixed_calling_station"}
    baseline = run_fixed_strategy(plan, "development", "heuristic", None, "base")
    treatment = run_fixed_strategy(
        plan, "development", "heuristic", None, "mixed", opponent_policies=policies
    )
    repeated = run_fixed_strategy(
        plan, "development", "heuristic", None, "repeat", opponent_policies=policies
    )
    report = compare_fixed_strategy(baseline, treatment)

    assert report["fixed_policies"] == {"0": "fixed_bluffer", "2": "fixed_calling_station"}
    assert set(report["fixed_opponents"]) == {"0", "2"}
    bluffer = report["fixed_opponents"]["0"]
    station = report["fixed_opponents"]["2"]
    assert bluffer["policy"] == "fixed_bluffer"
    assert station["policy"] == "fixed_calling_station"
    assert set(bluffer["action_counts"]) <= {"bet", "raise", "call", "check"}
    assert set(station["action_counts"]) <= {"call", "check"}
    for profile in (bluffer, station):
        total = sum(profile["action_counts"].values())
        assert total > 0
        assert sum(sum(x.values()) for x in profile["action_by_street"].values()) == total
        assert sum(sum(x.values()) for x in profile["action_by_strength"].values()) == total
    assert sum(report["fixed_opponent_action_counts"].values()) == sum(
        sum(profile["action_counts"].values()) for profile in (bluffer, station)
    )
    for run, repeat in zip(treatment["runs"], repeated["runs"], strict=True):
        assert run["trace_sha256"] == repeat["trace_sha256"]
        assert run["role_seat_counts"] == [[24] * 4] * 4
        assert run["role_button_counts"] == [[24] * 4] * 4


@pytest.mark.parametrize(
    ("policy", "policies", "message"),
    [
        ("fixed_bluffer", {1: "fixed_nit"}, "cannot be combined"),
        (None, {}, "must not be empty"),
        (None, {3: "fixed_nit"}, "fixed opponent slot"),
        (None, {True: "fixed_nit"}, "fixed opponent slot"),
        (None, {0: "not_a_policy"}, "unsupported fixed strategy"),
    ],
)
def test_multiple_fixed_opponent_validation(policy, policies, message):
    plan = create_plan([7001, 7002], [8001, 8002], 96, [["random", "heuristic", "tight_passive"]])
    with pytest.raises(ValueError, match=message):
        run_fixed_strategy(
            plan, "development", "heuristic", policy, "invalid", opponent_policies=policies
        )


def test_multiple_fixed_opponents_reject_single_policy_slot():
    plan = create_plan([7001, 7002], [8001, 8002], 96, [["random", "heuristic", "tight_passive"]])
    with pytest.raises(ValueError, match="opponent_slot applies only"):
        run_fixed_strategy(
            plan, "development", "heuristic", None, "invalid", opponent_slot=1,
            opponent_policies={0: "fixed_nit"},
        )


def test_comparison_supports_legacy_single_opponent_results():
    plan = create_plan([7001, 7002], [8001, 8002], 96, [["random", "heuristic", "tight_passive"]])
    baseline = run_fixed_strategy(plan, "development", "heuristic", None, "base")
    treatment = run_fixed_strategy(plan, "development", "heuristic", "fixed_nit", "nit")
    for result in (baseline, treatment):
        del result["fixed_policies"]
        for row in result["runs"]:
            del row["fixed_opponents"]
    report = compare_fixed_strategy(baseline, treatment)
    assert report["fixed_strategy"] == "fixed_nit"
    assert report["fixed_policies"] == {"0": "fixed_nit"}
    assert "fixed_opponents" not in report


def test_multiple_fixed_opponents_cli_and_duplicate_slot(tmp_path):
    plan = create_plan([7001, 7002], [8001, 8002], 96, [["random", "heuristic", "tight_passive"]])
    plan_path = tmp_path / "plan.json"
    output = tmp_path / "result.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    command = [
        sys.executable, "-m", "poker.match.fixed_strategy", "run",
        "--plan", str(plan_path), "--split", "development", "--target-agent", "heuristic",
        "--label", "mixed", "--opponent-policy", "0", "fixed_bluffer",
        "--opponent-policy", "2", "fixed_calling_station", "--output", str(output),
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["fixed_policies"] == {"0": "fixed_bluffer", "2": "fixed_calling_station"}
    duplicate = subprocess.run(
        command + ["--opponent-policy", "0", "fixed_nit"],
        capture_output=True, text=True,
    )
    assert duplicate.returncode != 0
    assert "duplicate fixed opponent slot" in duplicate.stderr
