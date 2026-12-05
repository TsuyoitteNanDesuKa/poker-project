import copy
import json
import random

import pytest

from poker.agents import create_agent
from poker.agents.supervised_tree import (
    DEFAULT_MODEL_PATH,
    SupervisedTreeAgent,
)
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


def test_model_identity_persists_and_legacy_empty_state_still_loads():
    agent = SupervisedTreeAgent()
    saved = agent.persistence_state()
    restored = SupervisedTreeAgent()
    restored.restore_persistence_state(saved)
    restored.restore_persistence_state({})
    assert restored.persistence_state() == saved

    changed = {**saved, "model_sha256": "0" * 64}
    with pytest.raises(ValueError, match="version differs"):
        restored.restore_persistence_state(changed)


def test_invalid_candidate_model_does_not_disturb_loaded_agent(tmp_path):
    active = SupervisedTreeAgent()
    invalid_model = json.loads(DEFAULT_MODEL_PATH.read_text(encoding="utf-8"))
    invalid_model["schema_version"] = 999
    candidate_path = tmp_path / "candidate.json"
    candidate_path.write_text(json.dumps(invalid_model), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported model"):
        SupervisedTreeAgent(candidate_path)

    state = HOLDEM.initial_state(random.Random(82))
    action = active.act(state, state.current_player(), random.Random(83))
    assert action in state.legal_actions()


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
