"""Marginal feature and action-label drift screening for policy datasets."""

from __future__ import annotations

from collections import Counter
from typing import Any

from poker.ai_testing.dataset import ACTION_LABELS, FEATURE_KEYS

DEFAULT_DRIFT_THRESHOLD = 0.1


def _value_bucket(name: str, value: Any) -> str:
    if name == "pot":
        return "0-4" if value <= 4 else "5-9" if value <= 9 else "10-19" if value <= 19 else "20+"
    if name == "to_call":
        return "0" if value == 0 else "1-2" if value <= 2 else "3-4" if value <= 4 else "5+"
    return str(value)


def _total_variation(left: Counter[str], right: Counter[str]) -> float:
    left_total = sum(left.values())
    right_total = sum(right.values())
    keys = set(left) | set(right)
    return 0.5 * sum(
        abs(left[key] / left_total - right[key] / right_total)
        for key in keys
    )


def compare_distributions(
    reference: list[dict[str, Any]],
    current: list[dict[str, Any]],
    threshold: float = DEFAULT_DRIFT_THRESHOLD,
) -> dict[str, Any]:
    """Compare marginal feature and label distributions; this is a screening signal."""
    if not reference or not current:
        raise ValueError("drift comparison requires non-empty datasets")
    if not 0.0 < threshold <= 1.0:
        raise ValueError("drift threshold must be in (0, 1]")
    feature_counts = {
        key: (Counter(), Counter())
        for key in FEATURE_KEYS
        if key != "legal_mask"
    }
    for label in ACTION_LABELS:
        feature_counts[f"legal_mask.{label}"] = (Counter(), Counter())
    reference_labels: Counter[str] = Counter()
    current_labels: Counter[str] = Counter()

    for split_index, rows in enumerate((reference, current)):
        labels = reference_labels if split_index == 0 else current_labels
        for row in rows:
            if not isinstance(row, dict) or set(row) != {
                "group_id", "decision_id", "features", "label"
            }:
                raise ValueError("invalid row schema in drift comparison")
            features = row["features"]
            if not isinstance(features, dict) or set(features) != set(FEATURE_KEYS):
                raise ValueError("feature schema mismatch in drift comparison")
            if row["label"] not in ACTION_LABELS:
                raise ValueError("invalid action label in drift comparison")
            labels[row["label"]] += 1
            for name in FEATURE_KEYS:
                if name == "legal_mask":
                    mask = features[name]
                    if not isinstance(mask, dict) or set(mask) != set(ACTION_LABELS):
                        raise ValueError("invalid legal mask in drift comparison")
                    for action in ACTION_LABELS:
                        key = f"legal_mask.{action}"
                        feature_counts[key][split_index][str(mask[action])] += 1
                else:
                    value = _value_bucket(name, features[name])
                    feature_counts[name][split_index][value] += 1

    feature_tvd = {
        name: _total_variation(*counts)
        for name, counts in sorted(feature_counts.items())
    }
    label_tvd = _total_variation(reference_labels, current_labels)
    maximum_feature_tvd = max(feature_tvd.values())
    return {
        "threshold": threshold,
        "reference_samples": len(reference),
        "current_samples": len(current),
        "feature_tvd": feature_tvd,
        "max_feature_tvd": maximum_feature_tvd,
        "label_tvd": label_tvd,
        "input_drift_detected": maximum_feature_tvd > threshold,
        "label_distribution_drift_detected": label_tvd > threshold,
        "limitations": [
            "Marginal total-variation scores do not detect conditional or interaction drift.",
            "The threshold is a screening trigger, not a statistical acceptance boundary.",
            "Detected drift does not prove a performance loss; no detected drift does not prove robustness.",
        ],
    }
