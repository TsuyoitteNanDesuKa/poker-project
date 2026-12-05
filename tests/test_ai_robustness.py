import copy
import random

from poker.agents.bandit import BanditAgent, _Arm
from poker.agents import create_agent
from poker.ai_testing.dataset import generate_dataset
from poker.ai_testing.drift import compare_distributions
from poker.core.actions import ActionKind
from poker.core.games import HOLDEM
from tests.helpers import holdem_street_states


def _small_dataset():
    return generate_dataset([101], [202], [303], hands_per_seed=2)


def test_policy_stays_legal_across_streets_aggressive_caps_and_seeded_hands():
    agent = create_agent("supervised_tree", "holdem")
    for state in holdem_street_states():
        player = state.current_player()
        assert agent.act(state, player, random.Random(7)) in state.legal_actions()

    state = HOLDEM.initial_state(random.Random(730), button=3)
    while any(action.kind is ActionKind.RAISE for action in state.legal_actions()):
        raise_action = next(
            action for action in state.legal_actions() if action.kind is ActionKind.RAISE
        )
        state = state.apply(raise_action)
    assert state.to_call > 0
    assert all(action.kind is not ActionKind.RAISE for action in state.legal_actions())
    assert agent.act(state, state.current_player(), random.Random(8)) in state.legal_actions()

    for seed in range(8):
        state = HOLDEM.initial_state(random.Random(seed), button=seed % 4)
        rng = random.Random(seed + 100)
        decisions = 0
        while not state.is_terminal:
            player = state.current_player()
            action = agent.act(state, player, rng)
            assert action in state.legal_actions()
            state = state.apply(action)
            decisions += 1
            assert decisions <= 200
        assert decisions > 0


def test_drift_report_separates_feature_shift_from_action_distribution_shift():
    dataset = _small_dataset()
    reference = dataset["splits"]["train"]

    feature_shift = copy.deepcopy(reference)
    for row in feature_shift:
        row["features"]["position"] = 0
    feature_report = compare_distributions(reference, feature_shift)
    assert feature_report["input_drift_detected"]
    assert feature_report["max_feature_tvd"] > 0.1
    assert feature_report["label_tvd"] == 0
    assert not feature_report["label_distribution_drift_detected"]

    target_shift = copy.deepcopy(reference)
    for row in target_shift:
        legal = row["features"]["legal_mask"]
        row["label"] = next(
            label
            for label, allowed in legal.items()
            if allowed and label != row["label"]
        ) if sum(legal.values()) > 1 else row["label"]
    target_report = compare_distributions(reference, target_shift)
    assert target_report["max_feature_tvd"] == 0
    assert target_report["label_distribution_drift_detected"]
    assert target_report["label_tvd"] > 0.1


def test_single_large_net_reward_can_dominate_bandit_profile_selection():
    agent = BanditAgent(exploration=0.0)
    agent.set_opponent("high-variance")
    agent._arms["high-variance"] = {
        name: _Arm(count=10, reward=500.0 if name == "loose_aggressive" else 0.0)
        for name in agent.profiles
    }

    state = HOLDEM.initial_state(random.Random(91))
    action = agent.act(state, state.current_player(), random.Random(92))

    assert action in state.legal_actions()
    assert agent._selected == "loose_aggressive"
    assert agent.learning_summary()["high-variance"]["loose_aggressive"]["mean_return"] == 50.0
