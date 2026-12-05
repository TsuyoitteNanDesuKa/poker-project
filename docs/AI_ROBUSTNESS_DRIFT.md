# Policy robustness, drift, and reward-risk evidence

## Scope and guardrails

This evidence is for the synthetic `supervised_tree` candidate and existing
online `bandit` behavior. It is an exploratory test record, not a strength or
deployment acceptance claim. Drift uses marginal total-variation distance
(TVD) and a screening threshold of **0.10**. That threshold is an investigation
trigger, not a statistically calibrated boundary.

The checker separates feature-distribution changes from action-label
distribution changes. It does not measure conditional or interaction drift,
and a drift flag alone cannot establish performance loss or robustness.

## Hard valid states and reward exposure

[`test_ai_robustness.py`](../tests/test_ai_robustness.py) checks that the
exported policy always returns a legal action:

- on each of the four Hold'em streets;
- after the table reaches its per-street raise cap while a call is still due;
- throughout eight seeded policy-versus-itself hands, with a 200-decision
  safety bound per hand.

The same file includes a reproducible reward-outlier stress case. A single
large cumulative raw net-return difference gives the loose-aggressive UCB arm
a mean reward of 50 chips/hand versus zero for the other arms and makes it the
selected profile when exploration is zero. This demonstrates sensitivity to
reward scale/outliers; it is not evidence that the game reward is invalid or
that the agent exploited a real match. No reward clipping or correction is
claimed.

## Drift screening

`compare_distributions` in
[`drift.py`](../src/poker/ai_testing/drift.py) reports per-feature marginal
TVD, maximum feature TVD, action-label TVD, and threshold flags. Synthetic
tests create two distinct shifts:

1. Setting every position feature to seat offset 0 changes the input
   distribution while preserving labels; the input flag fires and label TVD
   remains zero.
2. Changing labels only to other legal labels preserves all input features;
   the label-distribution flag fires while feature TVD remains zero.

For the real training-to-held-out comparison (2,756 train decisions and 688
test decisions), the report records maximum feature TVD **0.1411** (hole-low
rank), and action-label TVD **0.0085**. The input screening flag is therefore
set while the marginal label flag is not. Full feature-level values are in
[`heuristic_tree_v1_report.json`](../data/ai_testing/heuristic_tree_v1_report.json).
This difference is a reason to inspect the shifted samples and per-slice
performance, not a diagnosis of harmful drift.

The selected unlimited-depth tree has macro-F1 **0.8673** on train,
**0.6379** on validation, and **0.6173** on the held-out test. The gap is a
clear overfitting warning; validation selection did not eliminate it. The
candidate is retained as a traceable testing example, not promoted as a
stronger strategy.

## Opponent-mix and net-return pilot

The paired harness compares the supervised policy with the heuristic on the
same pre-generated deals. It uses two development seeds and two held-out test
seeds, 96 hands per seed, and these opponent mixes:

1. `heuristic`, `random`, `tight_passive`
2. `loose_aggressive`, `random`, `heuristic`
3. `opponent_model`, `tight_passive`, `random`

Candidate-minus-heuristic net chips per hand on the test split:

| Opponent mix | Mean difference | 95% CI |
| --- | ---: | ---: |
| heuristic / random / tight-passive | -4.13 | [-12.12, 3.86] |
| loose-aggressive / random / heuristic | +3.01 | [-1.31, 7.32] |
| opponent-model / tight-passive / random | -3.35 | [-10.79, 4.08] |
| Overall | -1.49 | [-8.07, 5.09] |

Development overall was -6.75 chips/hand (95% CI [-12.58, -0.91]). Each
interval is a normal approximation over only two seed-level paired means; the
sample is far below the required 50 seeds and 1,000 hands per seed. The
opponent-mix variation also shows why aggregate reward alone is insufficient.
These results are exploratory and do not establish improvement, regression,
or reliable adaptation.

The reproducible outputs and deal-seed lists are in
[`supervised_tree_match_pilot.json`](../data/ai_testing/supervised_tree_match_pilot.json).
Any future strength claim must use the roadmap's larger independent test
design, report per-mix uncertainty, and review outliers rather than selecting
only favorable reward outcomes.
