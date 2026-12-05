import copy
import random

import pytest

from poker.agents import create_agent
from poker.agents.supervised_tree import DEFAULT_MODEL_PATH
from poker.ai_testing.dataset import extract_features, generate_dataset
from poker.ai_testing.policy import (
    encode_features,
    load_model,
    policy_scores,
    sample_legal_label,
    select_legal_label,
    train_policy,
    validate_model,
)
from poker.core.games import HOLDEM


def _small_dataset():
    return generate_dataset([101], [202], [303], hands_per_seed=2)


def test_exported_policy_is_loadable_and_never_selects_an_illegal_action():
    state = HOLDEM.initial_state(random.Random(2))
    agent = create_agent("supervised_tree", "holdem")
    assert agent.key == "supervised_tree"
    action = agent.act(state, state.current_player(), random.Random(3))
    repeated = agent.act(state, state.current_player(), random.Random(3))
    assert action == repeated
    assert action in state.legal_actions()

    features = extract_features(state, state.current_player())
    scores = policy_scores(agent.model, encode_features(features))
    chosen = select_legal_label(scores, features["legal_mask"])
    assert features["legal_mask"][chosen]
    assert features["legal_mask"][
        sample_legal_label(scores, features["legal_mask"], random.Random(3))
    ]


def test_model_rejects_an_incompatible_action_schema():
    model = copy.deepcopy(load_model(DEFAULT_MODEL_PATH))
    model["classes"][0] = "not-an-action"
    with pytest.raises(ValueError, match="class schema"):
        validate_model(model)


def test_training_is_repeatable_and_test_labels_do_not_select_the_model():
    pytest.importorskip("sklearn")
    dataset = _small_dataset()
    model, report = train_policy(dataset)

    changed = copy.deepcopy(dataset)
    row = next(
        row
        for row in changed["splits"]["test"]
        if sum(row["features"]["legal_mask"].values()) > 1
    )
    row["label"] = next(
        label
        for label, legal in row["features"]["legal_mask"].items()
        if legal and label != row["label"]
    )
    changed_model, changed_report = train_policy(changed)

    assert model == changed_model
    assert report["selected_max_depth"] == changed_report["selected_max_depth"]
    assert report["test_used_for_selection"] is False
    assert report["final_test"] != changed_report["final_test"]
