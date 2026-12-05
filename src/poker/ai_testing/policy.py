"""Train and evaluate a small, exportable Hold'em decision-tree policy."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from poker.ai_testing.dataset import (
    ACTION_LABELS,
    DATASET_ID,
    FEATURE_KEYS,
    OPPONENT_STYLES,
    validate_dataset,
)
from poker.ai_testing.drift import compare_distributions

MODEL_ID = "supervised-holdem-tree-v1"
MODEL_SCHEMA_VERSION = 1
FEATURE_VECTOR_NAMES = (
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
    *(f"legal_{label}" for label in ACTION_LABELS),
)
DEPTH_CANDIDATES: tuple[int | None, ...] = (2, 4, 6, 8, None)


def encode_features(features: dict[str, Any]) -> list[float]:
    """Encode the versioned dataset features into a stable numeric vector."""
    if set(features) != set(FEATURE_KEYS):
        raise ValueError("feature schema mismatch")
    values = [
        features["street"],
        features["position"],
        features["hole_high"],
        features["hole_low"],
        int(features["suited"]),
        int(features["made_pair"]),
        features["hand_strength_bucket"],
        features["board_cards"],
        features["board_category"],
        features["to_call"],
        features["pot"],
        OPPONENT_STYLES.index(features["opponent_style"]),
    ]
    values.extend(int(features["legal_mask"][label]) for label in ACTION_LABELS)
    if any(type(value) not in (int, float) for value in values):
        raise ValueError("all encoded features must be numeric")
    return [float(value) for value in values]


def policy_scores(model: dict[str, Any], vector: list[float]) -> dict[str, float]:
    """Return class probabilities from the exported tree without sklearn."""
    node_index = 0
    for _ in range(len(model["nodes"]) + 1):
        node = model["nodes"][node_index]
        feature_index = node["feature_index"]
        if feature_index is None:
            counts = node["class_counts"]
            total = sum(counts)
            if total <= 0:
                raise ValueError("tree leaf has no training samples")
            return {
                label: counts[index] / total
                for index, label in enumerate(model["classes"])
            }
        node_index = (
            node["left"]
            if vector[feature_index] <= node["threshold"]
            else node["right"]
        )
    raise ValueError("decision tree contains a cycle")


def select_legal_label(
    scores: dict[str, float], legal_mask: dict[str, bool]
) -> str:
    if set(scores) != set(ACTION_LABELS) or set(legal_mask) != set(ACTION_LABELS):
        raise ValueError("action class schema mismatch")
    legal = [label for label in ACTION_LABELS if legal_mask[label]]
    if not legal:
        raise ValueError("no legal action is available")
    return max(legal, key=lambda label: (scores[label], -ACTION_LABELS.index(label)))


def sample_legal_label(
    scores: dict[str, float],
    legal_mask: dict[str, bool],
    rng: random.Random,
) -> str:
    if set(scores) != set(ACTION_LABELS) or set(legal_mask) != set(ACTION_LABELS):
        raise ValueError("action class schema mismatch")
    legal = [label for label in ACTION_LABELS if legal_mask[label]]
    if not legal:
        raise ValueError("no legal action is available")
    weights = [max(0.0, scores[label]) for label in legal]
    total = sum(weights)
    if total <= 0:
        return select_legal_label(scores, legal_mask)
    threshold = rng.random() * total
    for label, weight in zip(legal, weights, strict=True):
        threshold -= weight
        if threshold < 0:
            return label
    return legal[-1]


def validate_model(model: dict[str, Any]) -> None:
    expected_keys = {
        "model_id",
        "schema_version",
        "dataset_id",
        "feature_names",
        "classes",
        "training",
        "nodes",
    }
    if not isinstance(model, dict) or set(model) != expected_keys:
        raise ValueError("model schema mismatch")
    if (
        model["model_id"] != MODEL_ID
        or model["schema_version"] != MODEL_SCHEMA_VERSION
        or model["dataset_id"] != DATASET_ID
    ):
        raise ValueError("unsupported model or dataset version")
    if model["feature_names"] != list(FEATURE_VECTOR_NAMES):
        raise ValueError("model feature schema mismatch")
    if model["classes"] != list(ACTION_LABELS):
        raise ValueError("model class schema mismatch")
    nodes = model["nodes"]
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("model must contain tree nodes")
    for node in nodes:
        if not isinstance(node, dict) or set(node) != {
            "feature_index",
            "threshold",
            "left",
            "right",
            "class_counts",
        }:
            raise ValueError("invalid tree node")
        counts = node["class_counts"]
        if (
            not isinstance(counts, list)
            or len(counts) != len(ACTION_LABELS)
            or any(
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
                for value in counts
            )
        ):
            raise ValueError("invalid tree class counts")
        feature_index = node["feature_index"]
        if feature_index is None:
            if any(node[key] is not None for key in ("threshold", "left", "right")):
                raise ValueError("invalid leaf node")
            continue
        if (
            type(feature_index) is not int
            or not 0 <= feature_index < len(FEATURE_VECTOR_NAMES)
            or not isinstance(node["threshold"], (int, float))
            or not math.isfinite(node["threshold"])
            or any(
                type(node[key]) is not int or not 0 <= node[key] < len(nodes)
                for key in ("left", "right")
            )
            or node["left"] == node["right"]
        ):
            raise ValueError("invalid decision node")
    if not isinstance(model["training"], dict):
        raise ValueError("invalid training metadata")


def load_model_bytes(contents: bytes) -> dict[str, Any]:
    model = json.loads(contents)
    validate_model(model)
    return model


def load_model(path: Path) -> dict[str, Any]:
    return load_model_bytes(path.read_bytes())


def _classification_metrics(
    rows: list[dict[str, Any]], predictions: list[str]
) -> dict[str, Any]:
    if len(rows) != len(predictions) or not rows:
        raise ValueError("metrics require matching non-empty rows and predictions")
    matrix = {actual: {predicted: 0 for predicted in ACTION_LABELS} for actual in ACTION_LABELS}
    for row, prediction in zip(rows, predictions, strict=True):
        matrix[row["label"]][prediction] += 1
    total = len(rows)
    per_class = {}
    for label in ACTION_LABELS:
        true_positive = matrix[label][label]
        false_positive = sum(matrix[actual][label] for actual in ACTION_LABELS if actual != label)
        false_negative = sum(matrix[label][predicted] for predicted in ACTION_LABELS if predicted != label)
        support = sum(matrix[label].values())
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
    return {
        "samples": total,
        "accuracy": sum(matrix[label][label] for label in ACTION_LABELS) / total,
        "macro_precision": sum(item["precision"] for item in per_class.values()) / len(ACTION_LABELS),
        "macro_recall": sum(item["recall"] for item in per_class.values()) / len(ACTION_LABELS),
        "macro_f1": sum(item["f1"] for item in per_class.values()) / len(ACTION_LABELS),
        "weighted_f1": sum(
            item["f1"] * item["support"] for item in per_class.values()
        ) / total,
        "per_class": per_class,
        "confusion_matrix": matrix,
    }


def _predictions(estimator: Any, rows: list[dict[str, Any]]) -> list[str]:
    vectors = [encode_features(row["features"]) for row in rows]
    probabilities = estimator.predict_proba(vectors)
    classes = list(estimator.classes_)
    labels = []
    for row, vector, values in zip(rows, vectors, probabilities, strict=True):
        scores = {label: 0.0 for label in ACTION_LABELS}
        for label, probability in zip(classes, values, strict=True):
            scores[label] = float(probability)
        labels.append(select_legal_label(scores, row["features"]["legal_mask"]))
    return labels


def _export_model(estimator: Any, max_depth: int | None, random_state: int) -> dict[str, Any]:
    tree = estimator.tree_
    classes = list(estimator.classes_)
    nodes = []
    for index in range(tree.node_count):
        feature_index = int(tree.feature[index])
        leaf = feature_index < 0
        class_counts = [0.0] * len(ACTION_LABELS)
        for class_index, label in enumerate(classes):
            class_counts[ACTION_LABELS.index(label)] = float(tree.value[index][0][class_index])
        nodes.append(
            {
                "feature_index": None if leaf else feature_index,
                "threshold": None if leaf else float(tree.threshold[index]),
                "left": None if leaf else int(tree.children_left[index]),
                "right": None if leaf else int(tree.children_right[index]),
                "class_counts": class_counts,
            }
        )
    model = {
        "model_id": MODEL_ID,
        "schema_version": MODEL_SCHEMA_VERSION,
        "dataset_id": DATASET_ID,
        "feature_names": list(FEATURE_VECTOR_NAMES),
        "classes": list(ACTION_LABELS),
        "training": {
            "max_depth": max_depth,
            "min_samples_leaf": 2,
            "random_state": random_state,
        },
        "nodes": nodes,
    }
    validate_model(model)
    return model


def train_policy(
    dataset: dict[str, Any], random_state: int = 17
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        from sklearn.tree import DecisionTreeClassifier
    except ImportError as exc:
        raise RuntimeError(
            'Install the training extra with: python -m pip install -e ".[ml]"'
        ) from exc

    validate_dataset(dataset)
    train_rows = dataset["splits"]["train"]
    validation_rows = dataset["splits"]["validation"]
    test_rows = dataset["splits"]["test"]
    train_x = [encode_features(row["features"]) for row in train_rows]
    train_y = [row["label"] for row in train_rows]
    validation_results = []
    candidates = []

    for depth in DEPTH_CANDIDATES:
        estimator = DecisionTreeClassifier(
            max_depth=depth,
            min_samples_leaf=2,
            random_state=random_state,
        )
        estimator.fit(train_x, train_y)
        train_metrics = _classification_metrics(train_rows, _predictions(estimator, train_rows))
        validation_metrics = _classification_metrics(
            validation_rows, _predictions(estimator, validation_rows)
        )
        validation_results.append(
            {
                "max_depth": depth,
                "train": train_metrics,
                "validation": validation_metrics,
            }
        )
        candidates.append((validation_metrics["macro_f1"], depth, estimator))

    best_f1 = max(candidate[0] for candidate in candidates)
    tied = [candidate for candidate in candidates if candidate[0] == best_f1]
    _, selected_depth, selected_estimator = min(
        tied, key=lambda candidate: candidate[1] if candidate[1] is not None else math.inf
    )
    model = _export_model(selected_estimator, selected_depth, random_state)
    test_metrics = _classification_metrics(
        test_rows, _predictions(selected_estimator, test_rows)
    )
    report = {
        "model_id": MODEL_ID,
        "dataset_id": DATASET_ID,
        "selection_metric": "validation macro_f1; ties prefer shallower trees",
        "test_used_for_selection": False,
        "selected_max_depth": selected_depth,
        "random_state": random_state,
        "split_rows": {
            split: len(dataset["splits"][split])
            for split in ("train", "validation", "test")
        },
        "validation_search": validation_results,
        "final_test": test_metrics,
        "train_test_distribution_drift": compare_distributions(train_rows, test_rows),
    }
    return model, report


def train_files(
    dataset_path: Path,
    model_path: Path,
    report_path: Path,
    random_state: int = 17,
) -> dict[str, Any]:
    dataset_bytes = dataset_path.read_bytes()
    dataset = json.loads(dataset_bytes)
    model, report = train_policy(dataset, random_state)
    report["dataset_sha256"] = hashlib.sha256(dataset_bytes).hexdigest()
    report["model_node_count"] = len(model["nodes"])
    model_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text(json.dumps(model, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate a synthetic Hold'em policy")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--model-output", type=Path, required=True)
    parser.add_argument("--report-output", type=Path, required=True)
    parser.add_argument("--random-state", type=int, default=17)
    args = parser.parse_args()
    report = train_files(args.dataset, args.model_output, args.report_output, args.random_state)
    print(json.dumps({
        "model": str(args.model_output),
        "report": str(args.report_output),
        "selected_max_depth": report["selected_max_depth"],
        "final_test": report["final_test"],
    }, indent=2))


if __name__ == "__main__":
    main()
