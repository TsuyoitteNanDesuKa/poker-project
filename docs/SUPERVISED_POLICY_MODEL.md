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
The exported model is packaged at
[`heuristic_tree_v1.json`](../src/poker/agents/models/heuristic_tree_v1.json).
The wheel build was smoke-tested to confirm the resource is included and the
Hold'em agent loads it from an installed package.

Training environment: Python 3.13.15, scikit-learn 1.9.1, Windows 11,
CPU-only (Intel Core i5-10300H, 15.8 GB installed RAM). No GPU or accelerator
was used; the recorded timing pilot is environment-specific.

Reproduce the model and report from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[ml]"
.\.venv\Scripts\python.exe -m poker.ai_testing.policy `
  --dataset data\ai_testing\heuristic_v1.json `
  --model-output src\poker\agents\models\heuristic_tree_v1.json `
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

The model was compared to `HeuristicAgent` across three opponent mixes, with
two development and two held-out test seeds and 96 hands per seed. On test, the
overall difference was -1.49 chips/hand (95% CI [-8.07, 5.09]); per-mix
results, development results, drift screening, and reward-risk limitations
are recorded in the
[robustness and drift report](AI_ROBUSTNESS_DRIFT.md). This sample is far
below the roadmap acceptance design, so it is insufficient for a strength
conclusion and does not establish an improvement. A larger independent
50-seed, 1,056-hand-per-seed comparison found the tree below its teacher in
the tested mixes; see the report's
[expanded held-out comparison](AI_ROBUSTNESS_DRIFT.md#expanded-held-out-strength-comparison).
It remains exploratory rather than same-agent version acceptance.

## Session persistence and rollback

Session state records the model ID and SHA-256 of the exact packaged JSON.
Restoring an older session with an empty model state remains supported; a
non-empty state from a different model version fails explicitly instead of
silently switching policy. A failed candidate load leaves an already-running
agent usable. Deployment uses the fixed packaged artifact (there is no live
model hot-swap); rollback is redeployment of the previous package/model pair.
