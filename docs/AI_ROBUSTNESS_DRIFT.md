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
or reliable adaptation. The expanded evaluation below supersedes this pilot
for sample size, but does not turn a cross-agent comparison into version
acceptance.

The reproducible outputs and deal-seed lists are in
[`supervised_tree_match_pilot.json`](../data/ai_testing/supervised_tree_match_pilot.json).

## Expanded held-out strength comparison

The frozen `supervised_tree` model was compared with its `heuristic` teacher
using 50 independent test seeds (82000-82049), 1,056 hands per seed, and the
same three opponent mixes listed above. Two separate development seeds
(81000-81001) were run first; the model was not tuned from those or the held-out
results. The generated plan used pre-recorded deals; both agents were reset for
each seed/mix and role, seat, and button counts were validated. This is 150
seed/mix runs and 158,400 table hands per agent.

The test ran on Python 3.13.15 / Windows 11 at source commit
`8ec2f32ee680f4ff5580c8ecfe4ceb9b74b790cd`. The packaged tree model SHA-256 is
`5eb36c4a1fbde073bbfbac407082ae492d583dfeb0493614878a5371f1edbf1f`.
`heuristic` used its supported online tuner with an 8-hand window; the
supervised tree is fixed and has no tuner. Consequently this measures the two
available agent types as configured, not an isolated model change or equal
adaptation capability.

Candidate-minus-teacher net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Heuristic | Supervised tree | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +4.163 | -1.289 | -5.452 [-6.884, -4.019] |
| loose-aggressive / random / heuristic | +1.428 | -2.331 | -3.759 [-5.010, -2.508] |
| opponent-model / tight-passive / random | +2.032 | -1.674 | -3.706 [-5.149, -2.263] |
| Equal-weighted overall | +2.541 | -1.765 | -4.305 [-5.008, -3.603] |

The overall paired difference was negative for all 50 seeds; per-mix it was
negative in 41/50, 40/50, and 36/50 seeds respectively. No observations were
removed. The overall extremes were seed 82016 (-8.790 chips/hand) and seed
82007 (-0.229); neither exceeded three standard deviations from the overall
mean. The means are conditional on these opponent mixes and are not an
estimate of universal agent strength.

**Interpretation:** the supervised tree underperformed its teacher in these
conditions and should not be promoted as a stronger strategy. The harness
correctly reports `insufficient` for roadmap acceptance because the agent keys
differ, despite satisfying the 50-seed and 1,000-hand sample floors. The
mean decision times were 0.062 ms for the heuristic and 0.247 ms for the tree;
the median per-seed p95 values were 0.147 and 0.547 ms respectively. Total
wall-clock time was 478.4 seconds for the heuristic and 537.0 seconds for the
tree. These observations are not a latency acceptance result.

The full per-seed runs and paired comparison are
[`baseline`](../data/ai_testing/supervised_tree_strength_heuristic_baseline.json),
[`candidate`](../data/ai_testing/supervised_tree_strength_candidate.json), and
[`comparison`](../data/ai_testing/supervised_tree_strength_comparison.json).
The plan containing private deals remains outside the repository.
