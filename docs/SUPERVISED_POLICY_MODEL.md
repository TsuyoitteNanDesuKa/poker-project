# Supervised Hold'em policy model card

## Intended use and limitations

- **Model:** `supervised-holdem-tree-v1`, exported decision tree with 1,299 nodes.
- **Purpose:** demonstrate leakage-resistant training, validation-based model
  selection, model persistence, and AI test techniques in four-player Hold'em.
- **Teacher:** the seeded default `HeuristicAgent`; the model imitates its
  action labels and is not trained to maximize poker returns.
- **Out of scope:** human-play modeling, equilibrium strategy, production
  strength claims, or demographic fairness claims.
- **Inference:** the tree estimates action frequencies at a leaf. The agent
  samples from those probabilities after masking illegal actions, using the
  caller-provided RNG. The exported JSON model needs no scikit-learn at runtime.

## Data and training

The model was trained from
[`heuristic_v1.json`](../data/ai_testing/heuristic_v1.json), described in the
[dataset card](SYNTHETIC_HOLDEM_DATA.md). The train, validation, and test splits
contain 2,756, 729, and 688 decisions respectively, grouped by hand and
disjoint by seed. The test split was not used for fitting or model selection.

The trainer compares maximum tree depths 2, 4, 6, 8, and unlimited, selecting
the highest validation macro-F1 and preferring a shallower tree on ties.
`min_samples_leaf=2` and `random_state=17` are fixed. The selected model is
unlimited depth; the full train/validation curves and confusion matrix are
preserved in
[`heuristic_tree_v1_report.json`](../data/ai_testing/heuristic_tree_v1_report.json).
The exported model is
[`heuristic_tree_v1.json`](../models/ai_testing/heuristic_tree_v1.json).

Reproduce the model and report from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[ml]"
.\.venv\Scripts\python.exe -m poker.ai_testing.policy `
  --dataset data\ai_testing\heuristic_v1.json `
  --model-output models\ai_testing\heuristic_tree_v1.json `
  --report-output data\ai_testing\heuristic_tree_v1_report.json
```

The final held-out test results are:

| Metric | Result |
| --- | ---: |
| Accuracy | 0.6323 |
| Macro precision | 0.6198 |
| Macro recall | 0.6227 |
| Macro F1 | 0.6173 |
| Weighted F1 | 0.6326 |

These are action-imitation metrics, not poker-strength measures. In particular,
the `call` class has low recall (0.2787); the confusion matrix and all
per-class values are in the report.

## Separate gameplay pilot

The model and `HeuristicAgent` were compared using the paired experiment
harness with 96 hands per seed and one opponent mix
(`heuristic`, `random`, `tight_passive`). Development and test each used two
seeds; test seeds were held apart from development. The candidate-minus-
heuristic differences were -3.69 chips/hand on development (95% CI
[-9.79, 2.40]) and -4.13 chips/hand on test (95% CI [-12.12, 3.86]).
Mean decision time in the test pilot was 0.39 ms for the tree and 0.12 ms for
the heuristic. This pilot is far below the roadmap acceptance sample (50
seeds, 1,000 hands per seed, and same-agent version comparison), so it is
insufficient evidence for a strength conclusion and does not establish an
improvement.

The paired pilot data is
[`supervised_tree_match_pilot.json`](../data/ai_testing/supervised_tree_match_pilot.json).
