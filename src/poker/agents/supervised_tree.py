"""Inference-only agent for an exported, observation-based decision tree."""

from __future__ import annotations

import random
from pathlib import Path

from poker.agents.base import BaseAgent
from poker.ai_testing.dataset import extract_features
from poker.ai_testing.policy import (
    encode_features,
    load_model,
    policy_scores,
    sample_legal_label,
)
from poker.core.actions import Action
from poker.core.engine import LimitPokerState

DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parents[3]
    / "models"
    / "ai_testing"
    / "heuristic_tree_v1.json"
)


class SupervisedTreeAgent(BaseAgent):
    key = "supervised_tree"
    label_tr = "Supervised Decision Tree"
    description_tr = (
        "Uses a compact decision tree trained to imitate the seeded heuristic policy."
    )

    def __init__(self, model_path: Path | None = None) -> None:
        self.model = load_model(model_path or DEFAULT_MODEL_PATH)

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
