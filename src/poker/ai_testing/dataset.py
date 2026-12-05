"""Synthetic, observation-only Hold'em policy dataset generation and checks."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from poker.agents.heuristic import HeuristicAgent
from poker.core.actions import ActionKind
from poker.core.engine import LimitPokerState
from poker.core.games import HOLDEM
from poker.core.hand_eval import best_five

SCHEMA_VERSION = 1
DATASET_ID = "synthetic-holdem-heuristic-v1"
SPLITS = ("train", "validation", "test")
ACTION_LABELS = tuple(kind.value for kind in ActionKind)

FEATURE_KEYS = (
    "street",
    "position",
    "hole_high",
    "hole_low",
    "suited",
    "made_pair",
    "hand_strength_bucket",
    "board_cards",
    "board_category",
    "to_call",
    "pot",
    "opponent_style",
    "legal_mask",
)
OPPONENT_STYLES = ("unobserved", "passive", "mixed", "aggressive")
METADATA_KEYS = {
    "source",
    "license",
    "teacher_profile",
    "generator",
    "seed_splits",
    "hands_per_seed",
    "features",
    "labels",
    "hidden_card_fields_serialized",
}


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _derived_seed(seed: int, hand: int, stream: str, player: int = -1) -> int:
    token = f"{DATASET_ID}:{seed}:{hand}:{stream}:{player}"
    return int.from_bytes(hashlib.sha256(token.encode("ascii")).digest()[:8], "big")


def extract_features(state: LimitPokerState, player: int) -> dict[str, Any]:
    """Build model inputs exclusively from the acting player's observation."""
    if state.rules.name != "holdem":
        raise ValueError("synthetic policy data supports Hold'em only")
    if state.is_terminal or state.current_player() != player:
        raise ValueError("features require the acting player at a live decision")

    hole = sorted(state.hole_cards(player), key=lambda card: card.rank, reverse=True)
    board = state.revealed_public_cards
    legal = state.legal_actions()
    legal_kinds = {action.kind.value for action in legal}
    strength_agent = HeuristicAgent()
    strength, made_pair = strength_agent.hand_strength(state, player)

    observed = [
        action
        for actor, action in zip(state.action_actors(), state.history, strict=True)
        if actor != player
    ]
    if not observed:
        opponent_style = "unobserved"
    else:
        aggression = sum(
            action.kind in (ActionKind.BET, ActionKind.RAISE) for action in observed
        ) / len(observed)
        folds = sum(action.kind is ActionKind.FOLD for action in observed) / len(observed)
        if aggression >= 0.30:
            opponent_style = "aggressive"
        elif aggression <= 0.10 and folds >= 0.20:
            opponent_style = "passive"
        else:
            opponent_style = "mixed"

    return {
        "street": state.round_index,
        "position": (player - state.deal.button) % state.rules.num_players,
        "hole_high": hole[0].rank,
        "hole_low": hole[1].rank,
        "suited": hole[0].suit == hole[1].suit,
        "made_pair": made_pair,
        "hand_strength_bucket": strength_agent._bucket(strength),
        "board_cards": len(board),
        "board_category": best_five([*hole, *board])[0] if len(board) >= 3 else -1,
        "to_call": state.to_call,
        "pot": state.pot,
        "opponent_style": opponent_style,
        "legal_mask": {
            label: label in legal_kinds for label in ACTION_LABELS
        },
    }


def _validate_seeds(seed_splits: dict[str, list[int]], hands_per_seed: int) -> None:
    if set(seed_splits) != set(SPLITS):
        raise ValueError(f"seed_splits must contain exactly {SPLITS}")
    if type(hands_per_seed) is not int or hands_per_seed < 1:
        raise ValueError("hands_per_seed must be positive")
    seen: set[int] = set()
    for split in SPLITS:
        seeds = seed_splits[split]
        if not isinstance(seeds, list) or not seeds:
            raise ValueError(f"{split} seeds must be a non-empty list")
        if any(type(seed) is not int for seed in seeds):
            raise ValueError(f"{split} seeds must be integers")
        if len(set(seeds)) != len(seeds):
            raise ValueError(f"{split} seeds must be non-empty and unique")
        overlap = seen.intersection(seeds)
        if overlap:
            raise ValueError(f"seed leakage across splits: {sorted(overlap)}")
        seen.update(seeds)


def generate_dataset(
    train_seeds: list[int],
    validation_seeds: list[int],
    test_seeds: list[int],
    hands_per_seed: int = 8,
) -> dict[str, Any]:
    """Generate seeded teacher decisions, grouped by full hand for split safety."""
    seed_splits = {
        "train": list(train_seeds),
        "validation": list(validation_seeds),
        "test": list(test_seeds),
    }
    _validate_seeds(seed_splits, hands_per_seed)
    teacher = HeuristicAgent()
    splits: dict[str, list[dict[str, Any]]] = {name: [] for name in SPLITS}

    for split in SPLITS:
        for seed in seed_splits[split]:
            for hand_index in range(hands_per_seed):
                group_id = _digest(f"{DATASET_ID}:{split}:{seed}:{hand_index}")
                deal_rng = random.Random(_derived_seed(seed, hand_index, "deal"))
                button = hand_index % HOLDEM.num_players
                state = HOLDEM.initial_state(deal_rng, button=button)
                action_rngs = [
                    random.Random(_derived_seed(seed, hand_index, "action", player))
                    for player in range(HOLDEM.num_players)
                ]
                decision_index = 0
                while not state.is_terminal:
                    if decision_index >= 200:
                        raise RuntimeError("generated hand exceeded the action safety limit")
                    player = state.current_player()
                    features = extract_features(state, player)
                    action = teacher.act(state, player, action_rngs[player])
                    if action not in state.legal_actions():
                        raise RuntimeError("teacher returned an illegal training label")
                    splits[split].append(
                        {
                            "group_id": group_id,
                            "decision_id": _digest(f"{group_id}:{decision_index}"),
                            "features": features,
                            "label": action.kind.value,
                        }
                    )
                    state = state.apply(action)
                    decision_index += 1

    dataset: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "dataset_id": DATASET_ID,
        "metadata": {
            "source": "synthetic trajectories labeled by poker.agents.heuristic.HeuristicAgent",
            "license": (
                "Synthetic project-generated data; no third-party dataset or "
                "external data license is used or asserted."
            ),
            "teacher_profile": "HeuristicProfile defaults; seeded stochastic actions",
            "generator": "poker.ai_testing.dataset",
            "seed_splits": seed_splits,
            "hands_per_seed": hands_per_seed,
            "features": list(FEATURE_KEYS),
            "labels": list(ACTION_LABELS),
            "hidden_card_fields_serialized": False,
        },
        "splits": splits,
    }
    validate_dataset(dataset)
    return dataset


def validate_dataset(dataset: dict[str, Any]) -> dict[str, Any]:
    """Validate schema, visibility, labels, duplicate IDs, and split isolation."""
    if dataset.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported dataset schema_version")
    if dataset.get("dataset_id") != DATASET_ID:
        raise ValueError("unexpected dataset_id")
    metadata = dataset.get("metadata")
    splits = dataset.get("splits")
    if not isinstance(metadata, dict) or not isinstance(splits, dict):
        raise ValueError("dataset metadata and splits must be objects")
    if set(splits) != set(SPLITS):
        raise ValueError(f"dataset splits must contain exactly {SPLITS}")
    if set(metadata) != METADATA_KEYS:
        raise ValueError("dataset metadata schema mismatch")
    if metadata.get("hidden_card_fields_serialized") is not False:
        raise ValueError("dataset must declare that hidden card fields are not serialized")
    if any(not isinstance(metadata[key], str) or not metadata[key] for key in (
        "source", "license", "teacher_profile", "generator"
    )):
        raise ValueError("dataset provenance fields must be non-empty strings")
    if metadata.get("features") != list(FEATURE_KEYS):
        raise ValueError("feature schema mismatch")
    if metadata.get("labels") != list(ACTION_LABELS):
        raise ValueError("label schema mismatch")

    seed_splits = metadata.get("seed_splits")
    hands_per_seed = metadata.get("hands_per_seed")
    if not isinstance(seed_splits, dict) or type(hands_per_seed) is not int:
        raise ValueError("invalid seed split metadata")
    _validate_seeds(seed_splits, hands_per_seed)

    all_groups: dict[str, str] = {}
    seen_decisions: set[str] = set()
    summary: dict[str, Any] = {
        "valid": True,
        "dataset_id": DATASET_ID,
        "schema_version": SCHEMA_VERSION,
        "split_counts": {},
        "group_counts": {},
        "label_distribution": {},
        "street_distribution": {},
        "position_distribution": {},
        "opponent_style_distribution": {},
        "cross_split_group_overlap": [],
        "duplicate_decision_ids": 0,
    }
    for split in SPLITS:
        rows = splits[split]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{split} split must contain at least one row")
        split_groups: set[str] = set()
        labels: Counter[str] = Counter()
        streets: Counter[str] = Counter()
        positions: Counter[str] = Counter()
        styles: Counter[str] = Counter()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "group_id", "decision_id", "features", "label"
            }:
                raise ValueError(f"invalid record schema in {split}")
            group_id = row["group_id"]
            decision_id = row["decision_id"]
            features = row["features"]
            label = row["label"]
            if not isinstance(group_id, str) or not group_id:
                raise ValueError(f"invalid group_id in {split}")
            if not isinstance(decision_id, str) or not decision_id:
                raise ValueError(f"invalid decision_id in {split}")
            if decision_id in seen_decisions:
                summary["duplicate_decision_ids"] += 1
                raise ValueError("duplicate decision_id")
            seen_decisions.add(decision_id)
            prior_split = all_groups.get(group_id)
            if prior_split is not None and prior_split != split:
                summary["cross_split_group_overlap"].append(group_id)
                raise ValueError("hand group leaked across dataset splits")
            all_groups[group_id] = split
            split_groups.add(group_id)

            if not isinstance(features, dict) or set(features) != set(FEATURE_KEYS):
                raise ValueError(f"feature schema mismatch in {split}")
            if label not in ACTION_LABELS:
                raise ValueError(f"unknown label in {split}: {label}")
            legal_mask = features["legal_mask"]
            if (
                not isinstance(legal_mask, dict)
                or set(legal_mask) != set(ACTION_LABELS)
                or any(type(value) is not bool for value in legal_mask.values())
                or not any(legal_mask.values())
                or not legal_mask[label]
            ):
                raise ValueError(f"label is not legal or legal_mask is invalid in {split}")
            integer_ranges = {
                "street": (0, 3),
                "position": (0, HOLDEM.num_players - 1),
                "hole_high": (2, 14),
                "hole_low": (2, 14),
                "hand_strength_bucket": (0, 2),
                "board_cards": (0, 5),
                "board_category": (-1, 8),
                "to_call": (0, 1000),
                "pot": (0, 10000),
            }
            for name, (low, high) in integer_ranges.items():
                value = features[name]
                if type(value) is not int or not low <= value <= high:
                    raise ValueError(f"invalid {name} feature in {split}")
            if features["hole_high"] < features["hole_low"]:
                raise ValueError(f"hole ranks are not ordered in {split}")
            if type(features["suited"]) is not bool or type(features["made_pair"]) is not bool:
                raise ValueError(f"invalid boolean feature in {split}")
            if features["opponent_style"] not in OPPONENT_STYLES:
                raise ValueError(f"invalid opponent_style feature in {split}")

            labels[label] += 1
            streets[str(features["street"])] += 1
            positions[str(features["position"])] += 1
            styles[features["opponent_style"]] += 1
        summary["split_counts"][split] = len(rows)
        summary["group_counts"][split] = len(split_groups)
        expected_groups = len(seed_splits[split]) * hands_per_seed
        if len(split_groups) != expected_groups:
            raise ValueError(f"unexpected hand group count in {split}")
        summary["label_distribution"][split] = dict(sorted(labels.items()))
        summary.setdefault("missing_labels", {})[split] = sorted(
            set(ACTION_LABELS) - set(labels)
        )
        summary["street_distribution"][split] = dict(sorted(streets.items()))
        summary["position_distribution"][split] = dict(sorted(positions.items()))
        summary["opponent_style_distribution"][split] = dict(sorted(styles.items()))
    return summary


def write_dataset(dataset: dict[str, Any], output: Path, report_output: Path | None = None) -> Path:
    """Write the dataset and an adjacent quality report."""
    report = validate_dataset(dataset)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(dataset, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    report_path = report_output or output.with_name(f"{output.stem}_quality.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate an observation-only synthetic Hold'em dataset")
    parser.add_argument("--train-seeds", nargs="+", type=int, required=True)
    parser.add_argument("--validation-seeds", nargs="+", type=int, required=True)
    parser.add_argument("--test-seeds", nargs="+", type=int, required=True)
    parser.add_argument("--hands-per-seed", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report-output", type=Path)
    args = parser.parse_args()
    dataset = generate_dataset(
        args.train_seeds,
        args.validation_seeds,
        args.test_seeds,
        args.hands_per_seed,
    )
    report_path = write_dataset(dataset, args.output, args.report_output)
    print(f"Wrote {args.output} and quality report {report_path}")


if __name__ == "__main__":
    main()
