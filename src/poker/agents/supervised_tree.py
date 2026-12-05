"""Inference-only agent for an exported, observation-based decision tree."""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

from poker.agents.base import BaseAgent
from poker.ai_testing.dataset import extract_features
from poker.ai_testing.policy import (
    encode_features,
    load_model_bytes,
    policy_scores,
    sample_legal_label,
)
from poker.core.actions import Action
from poker.core.engine import LimitPokerState

DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent / "models" / "heuristic_tree_v1.json"
)


class SupervisedTreeAgent(BaseAgent):
    key = "supervised_tree"
    label_tr = "Supervised Decision Tree"
    description_tr = (
        "Uses a compact decision tree trained to imitate the seeded heuristic policy."
    )

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = model_path or DEFAULT_MODEL_PATH
        contents = self.model_path.read_bytes()
        self.model = load_model_bytes(contents)
        self.model_sha256 = hashlib.sha256(contents).hexdigest()

    def persistence_state(self) -> dict:
        return {
            "model_id": self.model["model_id"],
            "model_sha256": self.model_sha256,
        }

    def restore_persistence_state(self, data: dict) -> None:
        if not data:
            return
        if set(data) != {"model_id", "model_sha256"}:
            raise ValueError("invalid persisted supervised policy state")
        if (
            data["model_id"] != self.model["model_id"]
            or data["model_sha256"] != self.model_sha256
        ):
            raise ValueError(
                "persisted supervised policy version differs from the loaded model"
            )

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        features = extract_features(state, player)
        scores = policy_scores(self.model, encode_features(features))
        label = sample_legal_label(scores, features["legal_mask"], rng)
        matching = [action for action in state.legal_actions() if action.kind.value == label]
        if not matching:
            raise RuntimeError(f"trained policy selected unavailable action: {label}")
        return matching[-1] if label in ("bet", "raise") else matching[0]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        del state, player
        return (
            f"The supervised decision tree selected {action.kind.value} from the "
            "currently legal actions using public observations and the player's own cards."
        )
