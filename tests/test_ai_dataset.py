"""Reproducibility, leakage, visibility, and label checks for synthetic ML data."""

import json

import pytest

from poker.ai_testing.dataset import (
    ACTION_LABELS,
    FEATURE_KEYS,
    generate_dataset,
    extract_features,
    validate_dataset,
    write_dataset,
)
from poker.core.engine import Deal
from poker.core.games import HOLDEM
from tests.helpers import holdem_street_states


def _small_dataset():
    return generate_dataset([101], [202], [303], hands_per_seed=2)


def test_synthetic_dataset_is_reproducible_grouped_and_quality_reported(tmp_path):
    first = _small_dataset()
    repeated = _small_dataset()
    assert first == repeated
    report = validate_dataset(first)
    assert report["valid"]
    assert report["cross_split_group_overlap"] == []
    assert report["duplicate_decision_ids"] == 0
    assert set(report["split_counts"]) == {"train", "validation", "test"}
    assert set(report["group_counts"]) == {"train", "validation", "test"}
    assert all(
        row["label"] in ACTION_LABELS
        and set(row["features"]) == set(FEATURE_KEYS)
        for rows in first["splits"].values()
        for row in rows
    )

    output = tmp_path / "dataset.json"
    report_path = write_dataset(first, output)
    assert json.loads(output.read_text(encoding="utf-8")) == first
    assert json.loads(report_path.read_text(encoding="utf-8")) == report


def test_synthetic_dataset_rejects_seed_and_group_leakage():
    with pytest.raises(ValueError, match="seed leakage"):
        generate_dataset([1], [1], [3], hands_per_seed=1)

    dataset = _small_dataset()
    dataset["splits"]["validation"][0]["group_id"] = dataset["splits"]["train"][0]["group_id"]
    with pytest.raises(ValueError, match="group leaked"):
        validate_dataset(dataset)


def test_synthetic_dataset_rejects_illegal_labels_and_extra_hidden_fields():
    dataset = _small_dataset()
    row = dataset["splits"]["train"][0]
    row["features"]["legal_mask"][row["label"]] = False
    with pytest.raises(ValueError, match="label is not legal"):
        validate_dataset(dataset)

    dataset = _small_dataset()
    dataset["splits"]["train"][0]["hidden_cards"] = ["As", "Kd"]
    with pytest.raises(ValueError, match="record schema"):
        validate_dataset(dataset)

    dataset = _small_dataset()
    dataset["splits"]["train"][0]["features"]["hidden_cards"] = ["As", "Kd"]
    with pytest.raises(ValueError, match="feature schema"):
        validate_dataset(dataset)


def test_features_are_invariant_to_hidden_cards():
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
    deal = Deal(
        tuple(private),
        public,
        state.rules.cards_per_player,
        state.rules.num_players,
        state.deal.button,
    )
    changed = HOLDEM.state_from_deal(deal, state.history)
    assert changed.deal != state.deal
    assert extract_features(changed, player) == extract_features(state, player)
