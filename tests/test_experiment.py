"""Paired Hold'em experiment contract."""

import copy
import random

import pytest

from poker.agents.random_agent import RandomAgent
from poker.agents.heuristic import HeuristicAgent
from poker.core.cards import Card, Suit
from poker.core.engine import Deal
from poker.core.games import KUHN
from poker.match import experiment
from poker.match.metrics import confidence_interval_95
from poker.match.runner import play_hand


@pytest.fixture
def plan():
    return experiment.create_plan(
        [1, 2], [11, 12], 96, [["random", "random", "random"]]
    )


def test_plan_balances_each_role_button_and_permutation(plan):
    result = experiment.run_plan(plan, "development", "random", "baseline")
    assert [deal["button"] for deal in plan["deals"]["1"]] == list(range(4)) * 24
    for row in result["runs"]:
        assert row["seat_counts"] == [[24] * 4] * 4
        assert row["relative_button_counts"] == [[24] * 4] * 4
        assert row["permutation_button_counts"] == [[1] * 4] * 24
        assert sum(row["net"]) == pytest.approx(0)
        assert row["decisions"] > 0


def test_paired_deals_survive_different_random_consumption_and_reproduce(plan, monkeypatch):
    original_factory = experiment.create_agent
    original_play_hand = experiment.play_hand
    dealt = []
    tuners = []
    original_tuner = experiment.bind_tuner
    noisy = False

    class NoisyAgent(RandomAgent):
        def act(self, state, player, rng):
            for _ in range(37):
                rng.random()
            return super().act(state, player, rng)

    def bind(agent):
        tuner = original_tuner(agent)
        tuners.append(tuner)
        return tuner

    def record(*args, **kwargs):
        dealt.append(experiment._encode_deal(kwargs["deal"]))
        return original_play_hand(*args, **kwargs)

    # Apply the noisy implementation only to the first role of each fresh table.
    role_index = 0

    def create(key, variant):
        nonlocal role_index
        target = role_index % 4 == 0
        role_index += 1
        return NoisyAgent() if noisy and target else original_factory(key, variant)

    monkeypatch.setattr(experiment, "create_agent", create)
    monkeypatch.setattr(experiment, "bind_tuner", bind)
    monkeypatch.setattr(experiment, "play_hand", record)
    first = experiment.run_plan(plan, "development", "random", "before")
    first_deals = dealt[:]
    dealt.clear()
    noisy = True
    changed = experiment.run_plan(plan, "development", "random", "after")
    assert dealt == first_deals
    assert any(a["trace_sha256"] != b["trace_sha256"]
               for a, b in zip(first["runs"], changed["runs"]))
    assert all(tuner is not None and tuner.hands_observed == 96 for tuner in tuners)
    noisy = False
    repeated = experiment.run_plan(plan, "development", "random", "repeat")
    for first_row, repeated_row in zip(first["runs"], repeated["runs"]):
        assert first_row["trace_sha256"] == repeated_row["trace_sha256"]
        assert first_row["net"] == repeated_row["net"]


def test_compare_uses_paired_seed_means_and_rejects_mismatches(plan):
    baseline = experiment.run_plan(plan, "development", "random", "before")
    candidate = copy.deepcopy(baseline)
    candidate["label"] = "after"
    for row, difference in zip(candidate["runs"], [0.2, 0.4]):
        row["ev_per_hand"] += difference
        row["net"][0] += difference * 96
        row["net"][1] -= difference * 96
    report = experiment.compare_runs(baseline, candidate)
    assert report["overall"]["mean_difference"] == pytest.approx(0.3)
    assert report["overall"]["variance"] == pytest.approx(0.02)
    assert report["overall"]["ci95"] == pytest.approx(confidence_interval_95([0.2, 0.4]))
    assert report["acceptance"] == "insufficient"
    candidate["budgets"]["search_iterations"] += 1
    with pytest.raises(ValueError, match="budgets"):
        experiment.compare_runs(baseline, candidate)
    candidate["budgets"] = baseline["budgets"]
    candidate["runs"][0]["permutation_button_counts"][0][0] = 0
    with pytest.raises(ValueError, match="balance"):
        experiment.compare_runs(baseline, candidate)


def test_acceptance_requires_test_split_all_mix_thresholds_and_sample_size(plan):
    template = experiment.run_plan(plan, "development", "random", "baseline")
    template["split"] = "test"
    template["hands"] = 1056
    template["seeds"] = list(range(50))
    template["opponents"] *= 2
    template["runs"] = []
    for mix in range(2):
        for seed in template["seeds"]:
            template["runs"].append({
                "mix_index": mix,
                "seed": seed,
                "net": [0.0] * 4,
                "ev_per_hand": 0.0,
                "seat_counts": [[264] * 4] * 4,
                "relative_button_counts": [[264] * 4] * 4,
                "permutation_button_counts": [[11] * 4] * 24,
                "decisions": 1,
                "mean_decision_ms": 1.0,
                "p95_decision_ms": 1.0,
                "elapsed_seconds": 1.0,
            })
    candidate = copy.deepcopy(template)
    for row in candidate["runs"]:
        difference = 0.2 if row["mix_index"] == 0 else 0.1
        row["net"][0] = difference * 1056
        row["net"][1] = -difference * 1056
        row["ev_per_hand"] = difference
    report = experiment.compare_runs(template, candidate)
    assert report["overall"]["mean_difference"] == pytest.approx(0.15)
    assert report["acceptance"] == "pass"
    timed_baseline = copy.deepcopy(template)
    timed_candidate = copy.deepcopy(candidate)
    timed_baseline["mcts_time_budget_ms"] = timed_candidate["mcts_time_budget_ms"] = 10
    timed_report = experiment.compare_runs(timed_baseline, timed_candidate)
    assert timed_report["acceptance"] == "insufficient"
    assert not timed_report["acceptance_requirements"]["deterministic_iteration_budget"]
    for row in candidate["runs"]:
        if row["mix_index"] == 1:
            row["net"][0] = -0.06 * 1056
            row["net"][1] = 0.06 * 1056
            row["ev_per_hand"] = -0.06
    assert experiment.compare_runs(template, candidate)["acceptance"] == "fail"
    candidate["agent"] = "heuristic"
    assert experiment.compare_runs(template, candidate)["acceptance"] == "insufficient"


def test_back_to_back_replays_identical_scenarios_and_reports_differences(plan):
    baseline = experiment.run_plan(
        plan, "development", "random", "capture", capture_decisions=8
    )
    assert all(len(row["scenarios"]) == 8 for row in baseline["runs"])
    before = experiment.replay_decisions(baseline, "random", "before")
    repeated = experiment.replay_decisions(baseline, "random", "repeat")
    identical = experiment.compare_decisions(before, repeated)
    assert identical["decisions"] == 16
    assert identical["different_decisions"] == 0
    assert all(row["action"] == row["original_action"] for row in before["decisions"])
    with pytest.raises(ValueError, match="same agent"):
        experiment.replay_decisions(baseline, "tight_passive", "after")
    fresh_before = experiment.replay_decisions(baseline, "random", "fresh before", "fresh")
    after = experiment.replay_decisions(baseline, "tight_passive", "after", "fresh")
    report = experiment.compare_decisions(fresh_before, after)
    assert report["different_decisions"] > 0
    assert len(report["differences"]) == report["different_decisions"]
    for example in report["differences"]:
        assert example["baseline_action"] != example["candidate_action"]
        legal = {action["code"] for action in example["state"]["legal_actions"]}
        assert {example["baseline_action"], example["candidate_action"]} <= legal
        assert all(
            cards == [None, None]
            for seat, cards in enumerate(example["state"]["private"])
            if seat != example["player"]
        )
    altered = copy.deepcopy(after)
    altered["decisions"][0]["scenario_sha256"] = "wrong"
    with pytest.raises(ValueError, match="scenario"):
        experiment.compare_decisions(fresh_before, altered)
    with pytest.raises(ValueError, match="captured"):
        experiment.replay_decisions(
            experiment.run_plan(plan, "development", "random", "uncaptured"),
            "random", "uncaptured",
        )


@pytest.mark.parametrize(
    "key", ["heuristic", "opponent_model", "bandit", "contextual_bandit", "mcts"]
)
def test_captured_learned_state_reproduces_original_decision(plan, key):
    baseline = experiment.run_plan(
        plan, "development", key, "capture", search_iterations=6, capture_decisions=40
    )
    snapshots = [scenario for row in baseline["runs"] for scenario in row["scenarios"]]
    if key not in {"bandit", "contextual_bandit"}:
        assert any(scenario["tuner_state"]["hands"] >= 8 for scenario in snapshots)
    if key == "bandit":
        assert any(
            arm["count"] > 0
            for scenario in snapshots
            for arms in scenario["agent_state"]["arms"].values()
            for arm in arms.values()
        )
    if key == "contextual_bandit":
        assert any(
            scenario["agent_state"]["selected_contexts"]
            for scenario in snapshots
        )
    replay = experiment.replay_decisions(baseline, key, "replay")
    assert all(row["action"] == row["original_action"] for row in replay["decisions"])


def test_changed_version_is_compared_on_captured_adaptive_state(plan, monkeypatch):
    baseline = experiment.run_plan(
        plan, "development", "heuristic", "baseline", capture_decisions=40
    )
    before = experiment.replay_decisions(baseline, "heuristic", "before")
    original_factory = experiment.create_agent

    class ChangedHeuristic(HeuristicAgent):
        def act(self, state, player, rng):
            return state.legal_actions()[-1]

    def create(key, variant):
        return ChangedHeuristic() if key == "heuristic" else original_factory(key, variant)

    monkeypatch.setattr(experiment, "create_agent", create)
    after = experiment.replay_decisions(baseline, "heuristic", "after")
    report = experiment.compare_decisions(before, after)
    assert report["state_mode"] == "captured"
    assert report["different_decisions"] > 0
    assert report["decisions"] == 80


def test_experiment_compares_only_target_mcts_rollout_on_same_scenarios(plan):
    baseline = experiment.run_plan(
        plan, "development", "mcts", "random", search_iterations=4, capture_decisions=8
    )
    candidate = experiment.run_plan(
        plan, "development", "mcts", "heuristic",
        search_iterations=4, capture_decisions=8, mcts_rollout="heuristic",
        mcts_selection_policy="max_n",
    )
    report = experiment.compare_runs(baseline, candidate)
    assert report["baseline_mcts_rollout"] == "random"
    assert report["candidate_mcts_rollout"] == "heuristic"
    assert report["baseline_mcts_selection_policy"] == "coalition"
    assert report["candidate_mcts_selection_policy"] == "max_n"
    assert report["acceptance"] == "insufficient"
    before = experiment.replay_decisions(baseline, "mcts", "random")
    after = experiment.replay_decisions(
        baseline, "mcts", "heuristic", mcts_rollout="heuristic",
        mcts_selection_policy="max_n",
    )
    assert all(row["action"] == row["original_action"] for row in before["decisions"])
    comparison = experiment.compare_decisions(before, after)
    assert comparison["baseline_mcts_rollout"] == "random"
    assert comparison["candidate_mcts_rollout"] == "heuristic"
    assert comparison["baseline_mcts_selection_policy"] == "coalition"
    assert comparison["candidate_mcts_selection_policy"] == "max_n"
    candidate_replay = experiment.replay_decisions(candidate, "mcts", "candidate")
    assert all(row["action"] == row["original_action"] for row in candidate_replay["decisions"])
    fresh_other = experiment.replay_decisions(candidate, "random", "other", "fresh")
    assert fresh_other["mcts_rollout"] == "random"
    assert fresh_other["mcts_selection_policy"] == "coalition"
    with pytest.raises(ValueError, match="requires the mcts agent"):
        experiment.run_plan(plan, "development", "random", "bad", mcts_rollout="heuristic")
    with pytest.raises(ValueError, match="unknown MCTS"):
        experiment.run_plan(plan, "development", "mcts", "bad", mcts_rollout="invalid")
    with pytest.raises(ValueError, match="requires the mcts agent"):
        experiment.run_plan(
            plan, "development", "random", "bad", mcts_selection_policy="max_n"
        )


def test_timed_mcts_experiment_is_target_only_and_not_replayable(monkeypatch):
    plan = experiment.create_plan([1, 2], [11, 12], 96, [["mcts", "random", "random"]])
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    result = experiment.run_plan(
        plan, "development", "mcts", "timed", search_iterations=1,
        mcts_time_budget_ms=0.001,
    )
    assert configured[0].time_budget_ms == 0.001
    assert configured[1].time_budget_ms is None
    assert result["mcts_time_budget_ms"] == 0.001
    assert all(0 < row["timed_decisions"] <= row["timed_iterations"] for row in result["runs"])
    assert all(0 <= row["decisions_over_budget"] <= row["decisions"] for row in result["runs"])
    report = experiment.compare_runs(result, result)
    assert report["mcts_time_budget_ms"] == 0.001
    assert report["acceptance"] == "insufficient"
    with pytest.raises(ValueError, match="cannot be deterministically replayed"):
        experiment.replay_decisions(result, "mcts", "replay")
    with pytest.raises(ValueError, match="cannot be captured"):
        experiment.run_plan(
            plan, "development", "mcts", "capture", capture_decisions=1,
            mcts_time_budget_ms=1,
        )
    with pytest.raises(ValueError, match="requires the mcts agent"):
        experiment.run_plan(plan, "development", "random", "bad", mcts_time_budget_ms=1)
    mismatch = copy.deepcopy(result)
    mismatch["mcts_time_budget_ms"] = 2
    with pytest.raises(ValueError, match="mcts_time_budget_ms"):
        experiment.compare_runs(result, mismatch)


def test_experiment_rollout_setting_does_not_change_mcts_opponent(monkeypatch):
    plan = experiment.create_plan([1, 2], [11, 12], 96, [["mcts", "random", "random"]])
    configured = []
    configured_profiles = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        if isinstance(agent, HeuristicAgent):
            configured_profiles.append(agent.profile.call)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    experiment.run_plan(
        plan, "development", "mcts", "candidate",
        search_iterations=4, mcts_rollout="heuristic",
    )
    for offset in range(0, len(configured), 4):
        assert configured[offset].rollout_policy == "heuristic"
        assert configured[offset + 1].rollout_policy == "random"


def test_heuristic_call_equity_filter_configures_only_target(monkeypatch):
    plan = experiment.create_plan([1, 2], [11, 12], 96, [["heuristic", "random", "random"]])
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "equity-filter",
        heuristic_call_equity_samples=1,
    )
    for offset in range(0, len(configured), 4):
        assert getattr(configured[offset], "call_equity_samples", 0) == 1
        assert [
            getattr(agent, "call_equity_samples", 0)
            for agent in configured[offset + 1:offset + 4]
        ] == [
            0,
            0,
            0,
        ]
    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan,
            "development",
            "random",
            "invalid",
            heuristic_call_equity_samples=1,
        )

def test_heuristic_call_equity_filter_replays_as_target_configuration(plan):
    baseline = experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "baseline",
        capture_decisions=4,
    )
    before = experiment.replay_decisions(baseline, "heuristic", "baseline")
    after = experiment.replay_decisions(
        baseline,
        "heuristic",
        "filtered",
        heuristic_call_equity_samples=1,
    )
    report = experiment.compare_decisions(before, after)
    assert before["heuristic_call_equity_samples"] == 0
    assert after["heuristic_call_equity_samples"] == 1
    assert report["baseline_heuristic_call_equity_samples"] == 0
    assert report["candidate_heuristic_call_equity_samples"] == 1


def test_heuristic_raise_pair_override_only_changes_target_and_replays(plan, monkeypatch):
    plan = experiment.create_plan(
        [1, 2], [11, 12], 96, [["heuristic", "random", "random"]]
    )
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    candidate = experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "lower-pair-raise",
        capture_decisions=4,
        heuristic_raise_pair=0.7,
    )
    target, opponent, *_ = configured[:4]
    assert target.profile.raise_pair == pytest.approx(0.7)
    assert opponent.profile.raise_pair == pytest.approx(1.0)
    assert candidate["heuristic_raise_pair"] == pytest.approx(0.7)

    replay = experiment.replay_decisions(candidate, "heuristic", "replay")
    assert replay["heuristic_raise_pair"] == pytest.approx(0.7)
    report = experiment.compare_decisions(replay, replay)
    assert report["baseline_heuristic_raise_pair"] == pytest.approx(0.7)
    assert report["candidate_heuristic_raise_pair"] == pytest.approx(0.7)

    with pytest.raises(ValueError, match="between 0 and 1"):
        experiment.run_plan(
            plan, "development", "heuristic", "invalid", heuristic_raise_pair=1.1
        )
    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan, "development", "random", "invalid", heuristic_raise_pair=0.7
        )


def test_heuristic_medium_call_override_only_changes_target_and_replays(plan, monkeypatch):
    plan = experiment.create_plan(
        [1, 2], [11, 12], 96, [["heuristic", "heuristic", "random"]]
    )
    configured = []
    configured_profiles = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        if isinstance(agent, HeuristicAgent):
            configured_profiles.append(agent.profile.call)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    candidate = experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "medium-call-055",
        capture_decisions=4,
        heuristic_medium_call=0.55,
    )
    assert configured_profiles[:2] == [
        pytest.approx((0.0, 0.55, 0.95)),
        pytest.approx((0.0, 0.40, 0.95)),
    ]
    assert candidate["heuristic_medium_call"] == pytest.approx(0.55)

    replay = experiment.replay_decisions(candidate, "heuristic", "replay")
    assert replay["heuristic_medium_call"] == pytest.approx(0.55)
    report = experiment.compare_decisions(replay, replay)
    assert report["baseline_heuristic_medium_call"] == pytest.approx(0.55)
    assert report["candidate_heuristic_medium_call"] == pytest.approx(0.55)

    with pytest.raises(ValueError, match="between 0 and 1"):
        experiment.run_plan(
            plan, "development", "heuristic", "invalid", heuristic_medium_call=1.1
        )
    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan, "development", "random", "invalid", heuristic_medium_call=0.55
        )


def test_price_sensitive_medium_call_is_target_only_and_replays(plan, monkeypatch):
    plan = experiment.create_plan(
        [1, 2], [11, 12], 96, [["heuristic", "heuristic", "random"]]
    )
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    candidate = experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "pot-odds-medium-call",
        capture_decisions=4,
        heuristic_price_sensitive_medium_call=True,
    )
    assert [
        getattr(agent, "price_sensitive_medium_call", False)
        for agent in configured[:4]
    ] == [True, False, False, False]
    assert candidate["heuristic_price_sensitive_medium_call"] is True

    replay = experiment.replay_decisions(candidate, "heuristic", "replay")
    assert replay["heuristic_price_sensitive_medium_call"] is True
    report = experiment.compare_decisions(replay, replay)
    assert report["baseline_heuristic_price_sensitive_medium_call"] is True
    assert report["candidate_heuristic_price_sensitive_medium_call"] is True

    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan,
            "development",
            "random",
            "invalid",
            heuristic_price_sensitive_medium_call=True,
        )


def test_late_position_medium_raise_is_target_only_and_replays(plan, monkeypatch):
    plan = experiment.create_plan(
        [1, 2], [11, 12], 96, [["heuristic", "heuristic", "random"]]
    )
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    candidate = experiment.run_plan(
        plan,
        "development",
        "heuristic",
        "late-position-medium-raise",
        capture_decisions=4,
        heuristic_late_position_medium_raise=True,
    )
    assert [
        getattr(agent, "late_position_medium_raise", False)
        for agent in configured[:4]
    ] == [True, False, False, False]
    assert candidate["heuristic_late_position_medium_raise"] is True

    replay = experiment.replay_decisions(candidate, "heuristic", "replay")
    assert replay["heuristic_late_position_medium_raise"] is True
    report = experiment.compare_decisions(replay, replay)
    assert report["baseline_heuristic_late_position_medium_raise"] is True
    assert report["candidate_heuristic_late_position_medium_raise"] is True

    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan,
            "development",
            "random",
            "invalid",
            heuristic_late_position_medium_raise=True,
        )


def test_board_pair_medium_raise_is_target_only_and_replays(monkeypatch):
    plan = experiment.create_plan([1, 2], [11, 12], 96, [["heuristic"] * 3])
    configured = []
    original_configure = experiment._configure_agent

    def record(*args, **kwargs):
        agent, tuner = original_configure(*args, **kwargs)
        configured.append(agent.board_pair_medium_raise)
        return agent, tuner

    monkeypatch.setattr(experiment, "_configure_agent", record)
    result = experiment.run_plan(
        plan, "development", "heuristic", "candidate", capture_decisions=20,
        heuristic_board_pair_medium_raise=True,
    )
    assert configured[:4] == [True, False, False, False]
    assert result["heuristic_board_pair_medium_raise"] is True
    replay = experiment.replay_decisions(result, "heuristic", "replay")
    assert replay["heuristic_board_pair_medium_raise"] is True
    assert all(row["action"] == row["original_action"] for row in replay["decisions"])
    report = experiment.compare_decisions(replay, replay)
    assert report["candidate_heuristic_board_pair_medium_raise"] is True
    with pytest.raises(ValueError, match="requires the heuristic agent"):
        experiment.run_plan(
            plan, "development", "random", "invalid",
            heuristic_board_pair_medium_raise=True,
        )


@pytest.mark.parametrize(
    "development,test,hands,opponents",
    [
        ([1, 1], [2, 3], 96, [["random"] * 3]),
        ([1, 2], [2, 3], 96, [["random"] * 3]),
        ([1, 2], [3, 4], 1000, [["random"] * 3]),
        ([1, 2], [3, 4], 96, [["random"] * 2]),
        ([1, 2], [3, 4], 96, [["cfr"] * 3]),
    ],
)
def test_invalid_plans_are_rejected(development, test, hands, opponents):
    with pytest.raises(ValueError):
        experiment.create_plan(development, test, hands, opponents)


def test_modified_plan_is_rejected(plan):
    plan["deals"]["1"][0]["button"] = 1
    with pytest.raises(ValueError, match="plan differs"):
        experiment.run_plan(plan, "development", "random", "invalid")


def test_play_hand_rejects_conflicting_or_invalid_deal_inputs():
    rng = random.Random(1)
    deal = KUHN.initial_state(rng).deal
    agents = (RandomAgent(), RandomAgent())
    with pytest.raises(ValueError, match="button"):
        play_hand(KUHN, agents, rng, button=0, deal=deal)
    with pytest.raises(ValueError, match="random generator"):
        play_hand(KUHN, agents, rng, deal=deal, agent_rngs=[rng])
    invalid = Deal(private=deal.private, public=(Card(2, Suit.SPADES),))
    with pytest.raises(ValueError, match="deal does not match"):
        play_hand(KUHN, agents, rng, deal=invalid)
