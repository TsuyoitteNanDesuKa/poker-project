# Policy robustness, drift, and reward-risk evidence

## Ajan guclendirme hipotezleri: toplu sonuc

Farklar aday eksi baseline, esit agirlikli ortalama net fis/el ve tohum
ortalamalari uzerinden yaklasik %95 guven araligidir. Heuristic satirlari
ayni ajan anahtari ve uc rakip karmasi ile eslesmis karsilastirmalardir.
Gelistirme sonuclari kabul testi degildir; farkli tohum ve kosullardaki
satirlar dogrudan siralama veya meta-analiz olarak yorumlanmamalidir.

| Hipotez / aday | Veri ve kapsam | Fark [%95 GA] | Karar |
| --- | --- | --- | --- |
| [Postflop equity-call filtresi](#same-agent-heuristic-postflop-equity-call-filter) | Bagimsiz test, 50 tohum x 1056 el | -1.479 [-2.189, -0.769] | Kabul basarisiz; varsayilan kapali |
| [Ciftte raise: 1.0 -> 0.70](#heuristic-pair-raise-development-screen) | Gelistirme, 50 x 1056 | -2.316 [-3.358, -1.274] | Reddedildi; final test yok |
| [Medium call: 0.40 -> 0.55](#heuristic-medium-call-development-screen) | Gelistirme, 50 x 1056 | +0.628 [-0.367, +1.623] | Belirsiz; final test yok |
| [Pot odds'a duyarli medium call](#heuristic-pot-odds-sensitive-medium-call-development-screen) | Gelistirme, 50 x 1056 | -0.932 [-1.684, -0.179] | Reddedildi; final test yok |
| [Gec pozisyonda medium raise](#heuristic-late-position-medium-raise-development-screen) | Gelistirme, 50 x 1056 | +0.355 [-0.492, +1.202] | Belirsiz; final test yok |
| [Yalniz tahtadaki ciftte medium raise](#heuristic-board-only-pair-development-screen) | Gelistirme, 50 x 1056 | +0.197 [-0.566, +0.960] | Belirsiz; final test yok |

Ilgili diger ajan karsilastirmalari ayni heuristic degisiklik sinifi degildir:

| Aday | Veri ve kapsam | Fark [%95 GA] | Yorum |
| --- | --- | --- | --- |
| [Kural destekli MCTS rollout](MCTS_ROLLOUT_ACCEPTANCE.md) | Bagimsiz test, 50 x 1056, iki karma, 12 iterasyon | +0.590 [+0.392, +0.789] | Bu kosullarda kabul gecti; 400 iterasyonlu urun varsayilanina genellenmez |
| [Supervised tree / heuristic](#expanded-held-out-strength-comparison) | Bagimsiz test, 50 x 1056, uc karma | -4.305 [-5.008, -3.603] | Tree daha dusuk; farkli ajanlar, ayni-ajan kabul olcumu degil |
| [Contextual bandit / bandit](CONTEXTUAL_BANDIT_EXPLORATION.md) | Gelistirme pilotu, 8 x 192, iki karma | -0.648 [-2.108, +0.813] | Belirsiz; farkli ajanlar, kabul olcumu degil |
| [Koltuk bazli rakip modeli](SEAT_BASED_OPPONENT_MODEL.md) | Kontrollu sentetik davranis testi | Getiri farki olculmedi | Davranis kaniti var; guc iddiasi yok |

MCTS adayinin olumlu kabul sonucu sinirli deney kosullari icin gecerlidir;
heuristic varsayilaninin daha guclu oldugu gosterilmemistir. Araliklar
normal yaklasimlidir ve coklu hipotez/karmalara gore duzeltilmemistir.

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

## Same-agent heuristic: postflop equity call filter

The candidate prevents a `heuristic` target from calling postflop when a
16-sample Monte Carlo equity estimate is no greater than the current pot odds,
but only when its regular profile already selected call. The default sample
count remains zero. Heuristic opponents in the table keep the default
behavior, so only the target treatment changes. A preliminary 60-sample,
all-street development variant had a negative mean on two seeds and was costly;
it was narrowed to postflop and 16 samples before the held-out run.

The frozen candidate and baseline used the same `heuristic` agent key, source
commit `a8285bfeabfac2c5c5a63b23c80de4bf3b3f157f`, plan, adaptation window,
and RNG/deal setup. Development used seeds 83000-83001; the independent test
used seeds 84000-84049 with 1,056 hands per seed. Each variant completed 150
seed/mix runs (158,400 table hands). The two-seed development estimate was
inconclusive overall (+0.750 chips/hand; 95% CI [-0.078, 1.577]) and varied by
opponent mix; it was not treated as acceptance evidence.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +2.506 | +2.505 | -0.001 [-1.335, 1.334] |
| loose-aggressive / random / heuristic | +2.004 | +0.465 | -1.539 [-3.044, -0.034] |
| opponent-model / tight-passive / random | +3.619 | +0.722 | -2.897 [-4.270, -1.524] |
| Equal-weighted overall | +2.710 | +1.231 | -1.479 [-2.189, -0.769] |

The paired difference was negative for 35/50 equal-weighted seed means; no
observations were removed, and none was more than three standard deviations
from the overall mean. The harness reports **`fail`**: all design eligibility
checks passed (test split, 50 seeds, 1,000+ hands, same agent key), but the
overall effect is below the +0.05 threshold, its CI is below zero, and two
opponent-mix CI lower bounds are below the -0.05 regression guard.

The candidate also cost more: total wall-clock 1,265 s vs 571 s; mean decision
time 1.189 ms vs 0.073 ms; median per-seed p95 8.469 ms vs 0.158 ms. These are
environment-specific observations, not a latency test, but strengthen the
decision not to enable the filter by default. Keep the candidate opt-in; do
not tune it using these test seeds. Any follow-up candidate needs development
work and a fresh independent test split.

The development and test run artifacts, with no captured private-card
scenarios, are
[development baseline](../data/ai_testing/heuristic_call_equity_dev_baseline.json),
[development candidate](../data/ai_testing/heuristic_call_equity_dev_candidate.json),
[development comparison](../data/ai_testing/heuristic_call_equity_dev_comparison.json),
[test baseline](../data/ai_testing/heuristic_call_equity_test_baseline.json),
[test candidate](../data/ai_testing/heuristic_call_equity_test_candidate.json), and
[test comparison](../data/ai_testing/heuristic_call_equity_test_comparison.json).
The plan containing private deals remains outside the repository.

### Post-hoc action-slice diagnostic

The first ten already-used test seeds (84000-84009) were rerun only to collect
aggregate target action counts by street and hand-strength bucket. This is
descriptive telemetry, not an independent experiment or a new estimate of the
50-seed effect. Since actions change later game states, the baseline and
candidate slice counts are not paired decision outcomes; they must not be read
as counts of calls individually saved by the filter.

For medium-strength decisions facing a bet, the recorded counts were:

| Street | Baseline calls / folds | Candidate calls / folds | Candidate equity checks at/below pot odds |
| --- | ---: | ---: | ---: |
| Flop | 7,029 / 3,444 | 5,542 / 4,542 | 1,154 / 6,696 |
| Turn | 4,414 / 1,637 | 3,100 / 2,234 | 851 / 3,951 |
| River | 2,905 / 854 | 1,498 / 1,488 | 824 / 2,322 |

Across all postflop strength buckets, the filter evaluated 14,545
call-eligible decision states; 2,874 estimates (19.8%) were at or below pot
odds. Medium-strength decisions accounted for 12,969 checks, with 2,829
(21.8%) at or below pot odds. This shows where the candidate intervened most
often, but does not establish that those folds caused the observed return
loss. The full aggregate counts and
10-seed per-mix summaries are in the
[post-hoc diagnostic artifact](../data/ai_testing/heuristic_call_equity_posthoc_diagnostic.json);
no private deals or hand histories are included.

**Decision:** do not pursue this filter further. The pre-registered 50-seed
comparison failed, its decision cost rose substantially, and the post-hoc
slice analysis cannot reverse that result. A new heuristic hypothesis must
be selected on a separate development experiment and evaluated with fresh
held-out seeds.

## Heuristic pair-raise development screen

The next single-variable hypothesis was to lower `raise_pair` from 1.0 to
0.70. In the current policy, any hand marked as a pair takes the aggressive
action whenever it is available, regardless of pair rank or board context.
The experimental override changes only the target heuristic; default
opponents and product behavior are unchanged.

The comparison used a newly generated plan with 50 development seeds
(86000-86049), 1,056 hands per seed, and the same three opponent mixes as
above. The baseline and candidate used the same `heuristic` key, code commit
`c1ad829`, deal plan, adaptation window, and RNG scheme. Each variant completed
150 seed/mix runs. No private-card scenarios were captured. The plan's
independent test split was not run.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +4.067 | +1.349 | -2.718 [-4.486, -0.951] |
| loose-aggressive / random / heuristic | +2.580 | +0.783 | -1.797 [-3.671, +0.077] |
| opponent-model / tight-passive / random | +2.406 | -0.027 | -2.433 [-3.981, -0.885] |
| Equal-weighted overall | +3.018 | +0.702 | -2.316 [-3.358, -1.274] |

The equal-weighted difference was negative for 38/50 seed means, and every
opponent mix had a negative mean difference. This development screen rejects
the candidate; no held-out test run is warranted. Keep the override as an
experiment capability only, and do not deploy the profile change. A different
hypothesis is required before reserving fresh final-test seeds.

Full per-seed development runs and comparison:
[baseline](../data/ai_testing/heuristic_pair_raise_dev_baseline.json),
[candidate](../data/ai_testing/heuristic_pair_raise_dev_candidate.json), and
[comparison](../data/ai_testing/heuristic_pair_raise_dev_comparison.json).

## Heuristic medium-call development screen

A separate hypothesis increased only the target heuristic's medium-strength
call probability from 0.40 to 0.55. The motivation was that a single static
continuation probability might be too restrictive for the middle bucket; this
candidate adds no Monte Carlo computation. It does not change call behavior
for low/high buckets or any opponent.

The paired development screen used 50 seeds (89000-89049), 1,056 hands per
seed, and the same three opponent mixes. Baseline and candidate used the same
`heuristic` key, source commit `c608901`, plan, and adaptation window; each
completed 150 seed/mix runs. The test split was not run.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +4.343 | +3.915 | -0.428 [-2.212, +1.356] |
| loose-aggressive / random / heuristic | +1.079 | +1.627 | +0.548 [-0.693, +1.789] |
| opponent-model / tight-passive / random | +1.945 | +3.709 | +1.764 [-0.006, +3.534] |
| Equal-weighted overall | +2.456 | +3.084 | +0.628 [-0.367, +1.623] |

The aggregate difference was positive for 28/50 seed means, but its confidence
interval includes zero. The effect also varied across mixes, so this is not a
robust development signal for promotion to held-out testing. Keep the
0.55 setting as an experiment-only override; the default remains 0.40. The
candidate decision cost was close to baseline (mean 0.062 vs 0.058 ms), but
these wall-clock timings are not a latency test.

Development runs and comparison:
[baseline](../data/ai_testing/heuristic_medium_call_dev_baseline.json),
[candidate](../data/ai_testing/heuristic_medium_call_dev_candidate.json), and
[comparison](../data/ai_testing/heuristic_medium_call_dev_comparison.json).
No captured private-card scenarios or final-test results are included. Select
a materially different hypothesis on development data before reserving a new
held-out test split.

## Heuristic pot-odds-sensitive medium-call development screen

The next context-sensitive hypothesis conditioned medium-strength calls on
price rather than using one probability for every call. When pot odds were at
most 0.20, the target heuristic used a 0.70 call probability; at pot odds of
at least 0.40, it used 0.10. Between those points, the baseline 0.40
probability remained unchanged. Other strength buckets and opponents were not
modified. The setting is an experiment-only override and uses no equity
simulation.

The paired development screen used 50 new seeds (91000-91049), 1,056 hands
per seed, and the same three opponent mixes. Both variants used the same
pre-recorded plan; each completed 150 seed/mix runs. A separate seed range
(92000-92049) was reserved in the plan but not run. No private-card scenarios
were captured.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +3.309 | +1.844 | -1.465 [-2.872, -0.059] |
| loose-aggressive / random / heuristic | +0.566 | +0.572 | +0.006 [-1.251, +1.264] |
| opponent-model / tight-passive / random | +3.217 | +1.881 | -1.336 [-2.638, -0.033] |
| Equal-weighted overall | +2.364 | +1.432 | -0.932 [-1.684, -0.179] |

The overall paired difference was positive for 16/50 seed means. Two of the
three opponent mixes had negative mean differences with confidence intervals
below zero; the remaining mix was inconclusive. This development screen
rejects the policy. Do not run its reserved test split or enable the override
by default. The baseline and candidate mean decision times were 0.059 ms and
0.072 ms; these observations are not a latency test.

Development runs and comparison:
[baseline](../data/ai_testing/heuristic_price_sensitive_medium_call_dev_baseline.json),
[candidate](../data/ai_testing/heuristic_price_sensitive_medium_call_dev_candidate.json),
and
[comparison](../data/ai_testing/heuristic_price_sensitive_medium_call_dev_comparison.json).

## Heuristic late-position medium-raise development screen

The next hypothesis increased only the target heuristic's raise probability
for non-pair, medium-strength preflop hands by 0.20 in the latter half of the
engine's preflop action order. With the default profile, this changes the
probability from 0.45 to 0.65. The first actor anchors the position order;
pair handling, other positions, postflop decisions, and opponents are
unchanged. This remains an experiment-only override.

The paired development screen used 50 new seeds (93000-93049), 1,056 hands
per seed, and the same three opponent mixes. Both variants used the same
pre-recorded plan; each completed 150 seed/mix runs. A separate seed range
(94000-94049) was reserved in the plan but not run. No private-card scenarios
were captured.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +2.542 | +3.347 | +0.805 [-0.697, +2.308] |
| loose-aggressive / random / heuristic | +1.955 | +2.320 | +0.365 [-0.996, +1.726] |
| opponent-model / tight-passive / random | +2.692 | +2.587 | -0.105 [-1.495, +1.286] |
| Equal-weighted overall | +2.396 | +2.752 | +0.355 [-0.492, +1.202] |

The overall paired difference was positive for 28/50 seed means. All three
opponent-mix confidence intervals include zero, so the positive point estimate
is not a consistent development signal for promotion. Do not run the reserved
test split or enable the override by default. Mean decision times were 0.067
ms for baseline and 0.065 ms for candidate; these observations are not a
latency test.

Development runs and comparison:
[baseline](../data/ai_testing/heuristic_late_position_medium_raise_dev_baseline.json),
[candidate](../data/ai_testing/heuristic_late_position_medium_raise_dev_candidate.json),
and
[comparison](../data/ai_testing/heuristic_late_position_medium_raise_dev_comparison.json).

## Heuristic board-only pair development screen

The candidate addresses postflop hands whose best category is exactly one
pair and whose paired rank appears only on the board, not in either private
card. Instead of the target heuristic's `raise_pair` probability, it uses the
current medium-bucket aggression probability (initially 0.45 rather than
1.00). The online tuner can change that profile as play proceeds. Call
probabilities, private-card pairs, two-pair-or-better hands, preflop behavior,
opponents, and product defaults are unchanged, though action paths can diverge.
Kickers may still improve the board-only hand;
the rule does not claim that such hands are equivalent to playing the board.

Before observing results, promotion to a separate test was conditioned on a
positive overall 95% CI lower bound and every opponent-mix lower bound being
at least -0.05. This is a conservative development-screen criterion, not a
claim of final acceptance or an adjustment for repeated experiments.

The paired development screen used seeds 95000-95049, 1,056 hands per seed,
and the same three opponent mixes: 150 runs per variant. Both used source
commit `b1d8189`, the same plan, role RNG scheme and adaptation window. Seeds
96000-96049 were reserved but not run. No private-card scenarios were captured.

Candidate-minus-baseline net chips per hand (95% CIs use 50 paired seed means):

| Opponent mix | Baseline | Candidate | Difference |
| --- | ---: | ---: | ---: |
| heuristic / random / tight-passive | +3.436 | +3.704 | +0.268 [-1.183, +1.719] |
| loose-aggressive / random / heuristic | +0.193 | +1.044 | +0.851 [-0.244, +1.946] |
| opponent-model / tight-passive / random | +3.110 | +2.582 | -0.528 [-1.900, +0.845] |
| Equal-weighted overall | +2.246 | +2.443 | +0.197 [-0.566, +0.960] |

The overall paired difference was positive for 28/50 seed means. The overall
and all mix intervals include zero, so the prespecified promotion criterion is
not met. The candidate is inconclusive, remains opt-in, and was not tested on
the reserved split. Mean decision times were 0.061 ms for baseline and
0.104 ms for candidate; these wall-clock observations are not a latency test.
The extra hand evaluation is included in the candidate cost.

Development runs and comparison:
[baseline](../data/ai_testing/heuristic_board_pair_dev_baseline.json),
[candidate](../data/ai_testing/heuristic_board_pair_dev_candidate.json), and
[comparison](../data/ai_testing/heuristic_board_pair_dev_comparison.json).
