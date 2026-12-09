"""Paired experiments against non-adaptive Hold'em strategy profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any

from poker.agents import agent_catalog, create_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.fixed_strategy import FixedStrategyAgent, STRATEGY_KEYS
from poker.agents.heuristic import HeuristicAgent, STRENGTH_LABELS
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.tuning import bind_tuner
from poker.core.engine import LimitPokerState
from poker.core.games import HOLDEM
from poker.match import experiment
from poker.match.metrics import confidence_interval_95
from poker.match.runner import play_hand

ACTION_NAMES = ("fold", "check", "call", "bet", "raise")
ACTION_CODES = {
    "f": "fold",
    "x": "check",
    "c": "call",
    "b": "bet",
    "r": "raise",
}


def _counter(counter: Counter[str]) -> dict[str, int]:
    return {key: counter[key] for key in ACTION_NAMES if counter[key]}


def _configure_target(
    key: str,
    adaptive: bool,
    search_iterations: int,
    equity_samples: int,
) -> tuple[Any, Any]:
    if key not in agent_catalog("holdem"):
        raise ValueError(f"unsupported Hold'em target agent: {key}")
    agent = create_agent(key, "holdem")
    agent.set_adaptive(adaptive)
    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        agent.iterations = search_iterations
    elif isinstance(agent, EquityAgent):
        agent.samples = equity_samples
    tuner = bind_tuner(agent) if adaptive else None
    return agent, tuner


def run_fixed_strategy(
    plan: dict,
    split: str,
    target_agent: str,
    policy: str | None,
    label: str,
    opponent_slot: int = 0,
    adaptive_target: bool = False,
    search_iterations: int = 120,
    equity_samples: int = 60,
    adapt_window: int = 8,
    capture_decisions: int = 0,
    opponent_policies: dict[int, str] | None = None,
) -> dict:
    """Run a baseline or replace specified opponent roles with fixed policies."""
    experiment.validate_plan(plan)
    if split not in ("development", "test"):
        raise ValueError("split must be development or test")
    if policy is not None and policy not in STRATEGY_KEYS:
        raise ValueError(f"unsupported fixed strategy: {policy}")
    if not label.strip():
        raise ValueError("label must not be empty")
    if type(opponent_slot) is not int or not 0 <= opponent_slot < 3:
        raise ValueError("opponent_slot must be 0, 1, or 2")
    if opponent_policies is not None and policy is not None:
        raise ValueError("policy and opponent_policies cannot be combined")
    if opponent_policies is not None and opponent_slot != 0:
        raise ValueError("opponent_slot applies only to the single-policy option")
    if opponent_policies is not None and not opponent_policies:
        raise ValueError("opponent_policies must not be empty")
    policies = (
        dict(opponent_policies)
        if opponent_policies is not None
        else ({opponent_slot: policy} if policy is not None else {})
    )
    for slot, fixed_policy in policies.items():
        if type(slot) is not int or not 0 <= slot < 3:
            raise ValueError("fixed opponent slot must be 0, 1, or 2")
        if fixed_policy not in STRATEGY_KEYS:
            raise ValueError(f"unsupported fixed strategy: {fixed_policy}")
    if search_iterations < 1 or equity_samples < 1 or adapt_window < 2:
        raise ValueError("invalid agent budget or adaptation window")
    if capture_decisions < 0:
        raise ValueError("capture_decisions cannot be negative")

    runs = []
    for mix_index, opponent_mix in enumerate(plan["opponents"]):
        for seed in plan[f"{split}_seeds"]:
            target, tuner = _configure_target(
                target_agent, adaptive_target, search_iterations, equity_samples
            )
            if adaptive_target and tuner is None:
                raise ValueError(f"target agent does not support adaptation: {target_agent}")
            if tuner is not None:
                tuner.window = adapt_window
            initial_parameters = tuner.snapshot() if tuner is not None else {}
            opponents = []
            for slot, key in enumerate(opponent_mix):
                if slot in policies:
                    opponents.append(FixedStrategyAgent(policies[slot]))
                else:
                    opponent = create_agent(key, "holdem")
                    opponent.set_adaptive(False)
                    opponents.append(opponent)
            agents_by_role = [target, *opponents]

            target_actions: Counter[str] = Counter()
            target_by_street: dict[str, Counter[str]] = {}
            target_by_strength: dict[str, Counter[str]] = {}
            fixed_actions: Counter[str] = Counter()
            fixed_by_street: dict[str, Counter[str]] = {}
            fixed_by_slot = {
                slot: {
                    "action_counts": Counter(),
                    "action_by_street": {},
                    "action_by_strength": {},
                }
                for slot in policies
            }
            strength_agent = HeuristicAgent()
            phase_hands: Counter[str] = Counter()
            phase_net: dict[str, float] = {}
            phase_actions: dict[str, Counter[str]] = {}
            phase_by_street: dict[str, dict[str, Counter[str]]] = {}
            phase_by_strength: dict[str, dict[str, Counter[str]]] = {}
            role_seat_counts = [[0] * 4 for _ in range(4)]
            role_button_counts = [[0] * 4 for _ in range(4)]
            target_times: list[float] = []
            examples = []
            trace = hashlib.sha256()
            started = time.perf_counter()
            target_net = 0.0
            mix_deals = plan["deals"]

            for hand, encoded in enumerate(mix_deals[str(seed)]):
                deal = experiment.decode_deal(encoded)
                permutation_index = (hand // 4) % len(experiment.PERMUTATIONS)
                order = experiment.PERMUTATIONS[permutation_index]
                seated = tuple(agents_by_role[role] for role in order)
                rngs = tuple(
                    random.Random(experiment.seed_for("agent", seed, mix_index, hand, role))
                    for role in order
                )
                target_seat = order.index(0)
                phase = (
                    "pre_update" if tuner is not None and hand < adapt_window
                    else "after_first_update" if tuner is not None
                    else "not_adaptive"
                )
                phase_hands[phase] += 1
                timings: list[list[float]] = [[] for _ in range(4)]
                target_meta: dict[int, tuple[str, str, dict | None]] = {}
                fixed_meta: dict[int, tuple[int, str, str]] = {}

                def observe(state: LimitPokerState, player: int, rng) -> None:
                    role = order[player]
                    action_index = len(state.history)
                    if role == 0:
                        street = str(state.round_index)
                        strength, _ = strength_agent.hand_strength(state, player)
                        bucket = STRENGTH_LABELS[strength_agent._bucket(strength)]
                        target_by_street.setdefault(street, Counter())
                        target_by_strength.setdefault(bucket, Counter())
                        public_state = (
                            state.describe(viewer=player)
                            if len(examples) < capture_decisions else None
                        )
                        target_meta[action_index] = (street, bucket, public_state)
                    elif role - 1 in policies:
                        street = str(state.round_index)
                        fixed_by_street.setdefault(street, Counter())
                        strength, _ = strength_agent.hand_strength(state, player)
                        bucket = STRENGTH_LABELS[strength_agent._bucket(strength)]
                        fixed_meta[action_index] = (role - 1, street, bucket)

                _, record = play_hand(
                    HOLDEM,
                    seated,
                    random.Random(0),
                    deal=deal,
                    agent_rngs=rngs,
                    decision_times=timings,
                    decision_observer=observe,
                )
                target_seat = order.index(0)
                target_return = record.returns[target_seat]
                target_net += target_return
                phase_net[phase] = phase_net.get(phase, 0.0) + target_return
                if tuner is not None:
                    tuner.observe(target_return)
                for action_index, action_record in enumerate(record.actions):
                    role = order[action_record["player"]]
                    action = ACTION_CODES[action_record["action"]]
                    if role == 0:
                        target_actions[action] += 1
                        street, bucket, public_state = target_meta[action_index]
                        target_by_street[street][action] += 1
                        target_by_strength[bucket][action] += 1
                        phase_actions.setdefault(phase, Counter())[action] += 1
                        phase_by_street.setdefault(phase, {}).setdefault(
                            street, Counter()
                        )[action] += 1
                        phase_by_strength.setdefault(phase, {}).setdefault(
                            bucket, Counter()
                        )[action] += 1
                        if public_state is not None:
                            examples.append({
                                "hand": hand,
                                "player": action_record["player"],
                                "street": int(street),
                                "strength_bucket": bucket,
                                "state": public_state,
                                "action": action,
                            })
                    elif role - 1 in policies:
                        fixed_actions[action] += 1
                        slot, street, bucket = fixed_meta[action_index]
                        fixed_by_street[street][action] += 1
                        profile_counts = fixed_by_slot[slot]
                        profile_counts["action_counts"][action] += 1
                        profile_counts["action_by_street"].setdefault(
                            street, Counter()
                        )[action] += 1
                        profile_counts["action_by_strength"].setdefault(
                            bucket, Counter()
                        )[action] += 1
                # Role and button balance are independent of action trajectories.
                for seat, role in enumerate(order):
                    role_seat_counts[role][seat] += 1
                    role_button_counts[role][(seat - deal.button) % 4] += 1
                trace.update(json.dumps(
                    [record.actions, record.returns], sort_keys=True
                ).encode("utf-8"))
                for seat, role in enumerate(order):
                    if role == 0:
                        target_times.extend(timings[seat])

            runs.append({
                "mix_index": mix_index,
                "seed": seed,
                "target_net": target_net,
                "target_ev_per_hand": target_net / plan["hands"],
                "target_decisions": len(target_times),
                "target_mean_decision_ms": statistics.fmean(target_times) * 1000,
                "target_p95_decision_ms": sorted(target_times)[math.ceil(len(target_times) * 0.95) - 1] * 1000,
                "target_action_counts": _counter(target_actions),
                "target_action_by_street": {
                    key: _counter(value) for key, value in sorted(target_by_street.items())
                },
                "target_action_by_strength": {
                    key: _counter(value) for key, value in sorted(target_by_strength.items())
                },
                "fixed_action_counts": _counter(fixed_actions),
                "fixed_action_by_street": {
                    key: _counter(value) for key, value in sorted(fixed_by_street.items())
                },
                "fixed_opponents": {
                    str(slot): {
                        "policy": policies[slot],
                        "action_counts": _counter(counts["action_counts"]),
                        "action_by_street": {
                            key: _counter(value)
                            for key, value in sorted(counts["action_by_street"].items())
                        },
                        "action_by_strength": {
                            key: _counter(value)
                            for key, value in sorted(counts["action_by_strength"].items())
                        },
                    }
                    for slot, counts in sorted(fixed_by_slot.items())
                },
                "target_adaptation": {
                    "window_hands": adapt_window if tuner is not None else None,
                    "hands_observed": tuner.hands_observed if tuner is not None else 0,
                    "initial_parameters": initial_parameters,
                    "final_parameters": tuner.snapshot() if tuner is not None else {},
                    "phases": {
                        phase_name: {
                            "hands": phase_hands[phase_name],
                            "target_net": phase_net[phase_name],
                            "target_ev_per_hand": (
                                phase_net[phase_name] / phase_hands[phase_name]
                                if phase_hands[phase_name] else 0.0
                            ),
                            "action_counts": _counter(phase_actions.get(phase_name, Counter())),
                            "action_by_street": {
                                key: _counter(value)
                                for key, value in sorted(
                                    phase_by_street.get(phase_name, {}).items()
                                )
                            },
                            "action_by_strength": {
                                key: _counter(value)
                                for key, value in sorted(
                                    phase_by_strength.get(phase_name, {}).items()
                                )
                            },
                        }
                        for phase_name in sorted(phase_hands)
                    },
                },
                "role_seat_counts": role_seat_counts,
                "role_button_counts": role_button_counts,
                "trace_sha256": trace.hexdigest(),
                "elapsed_seconds": time.perf_counter() - started,
                "decisions": examples,
            })

    return {
        "version": 1,
        "plan_sha256": experiment.digest(plan),
        "split": split,
        "seeds": plan[f"{split}_seeds"],
        "hands": plan["hands"],
        "opponents": plan["opponents"],
        "target_agent": target_agent,
        "adaptive_target": adaptive_target,
        "policy": policy,
        "fixed_policies": {str(slot): value for slot, value in sorted(policies.items())},
        "opponent_slot": opponent_slot,
        "label": label,
        "budgets": {
            "search_iterations": search_iterations,
            "equity_samples": equity_samples,
            "adapt_window": adapt_window,
        },
        "source": experiment.source_metadata(),
        "python": experiment.platform.python_version(),
        "platform": experiment.platform.platform(),
        "runs": runs,
    }


def compare_fixed_strategy(baseline: dict, treatment: dict) -> dict:
    """Compare paired outcomes and behavioral distributions, not policy quality."""
    for key in (
        "version", "plan_sha256", "split", "seeds", "hands", "opponents",
        "target_agent", "adaptive_target", "opponent_slot", "budgets", "python",
        "platform", "source",
    ):
        if baseline[key] != treatment[key]:
            raise ValueError(f"fixed-strategy experiment mismatch: {key}")
    def fixed_policies(result: dict) -> dict[str, str]:
        if "fixed_policies" in result:
            return result["fixed_policies"]
        if result["policy"] is None:
            return {}
        return {str(result["opponent_slot"]): result["policy"]}

    baseline_policies = fixed_policies(baseline)
    treatment_policies = fixed_policies(treatment)
    if baseline_policies or not treatment_policies:
        raise ValueError("comparison requires a baseline and a fixed-policy treatment")
    expected = {
        (mix_index, seed)
        for mix_index in range(len(baseline["opponents"]))
        for seed in baseline["seeds"]
    }
    indexed = []
    for result in (baseline, treatment):
        rows = {(row["mix_index"], row["seed"]): row for row in result["runs"]}
        if len(rows) != len(result["runs"]) or set(rows) != expected:
            raise ValueError("missing or duplicate paired fixed-strategy runs")
        for row in rows.values():
            if (
                row["role_seat_counts"] != [[result["hands"] // 4] * 4] * 4
                or row["role_button_counts"] != [[result["hands"] // 4] * 4] * 4
            ):
                raise ValueError("fixed-strategy role or button balance is invalid")
        indexed.append(rows)

    mix_differences: dict[int, list[float]] = {}
    for mix_index in range(len(baseline["opponents"])):
        mix_differences[mix_index] = [
            (
                indexed[1][mix_index, seed]["target_net"]
                - indexed[0][mix_index, seed]["target_net"]
            ) / baseline["hands"]
            for seed in baseline["seeds"]
        ]
    overall = [
        statistics.fmean(mix_differences[mix][seed_index] for mix in mix_differences)
        for seed_index in range(len(baseline["seeds"]))
    ]

    def summary(values: list[float]) -> dict:
        return {
            "mean_difference": statistics.fmean(values),
            "variance": statistics.variance(values) if len(values) > 1 else 0.0,
            "ci95": list(confidence_interval_95(values)),
            "paired_differences": values,
        }

    def aggregate_action_counts(result: dict, field: str) -> dict[str, int]:
        total: Counter[str] = Counter()
        for row in result["runs"]:
            total.update(row[field])
        return dict(total)

    def aggregate_nested_counts(result: dict, field: str) -> dict[str, dict[str, int]]:
        total: dict[str, Counter[str]] = {}
        for row in result["runs"]:
            for group, counts in row[field].items():
                total.setdefault(group, Counter()).update(counts)
        return {
            group: dict(counts)
            for group, counts in sorted(total.items())
        }

    def aggregate_adaptation(result: dict) -> dict:
        phases: dict[str, dict] = {}
        parameter_snapshots = []
        for row in result["runs"]:
            adaptation = row["target_adaptation"]
            parameter_snapshots.append({
                "mix_index": row["mix_index"],
                "seed": row["seed"],
                "initial_parameters": adaptation["initial_parameters"],
                "final_parameters": adaptation["final_parameters"],
            })
            for name, phase in adaptation["phases"].items():
                summary = phases.setdefault(name, {
                    "hands": 0,
                    "target_net": 0.0,
                    "action_counts": Counter(),
                    "action_by_street": {},
                    "action_by_strength": {},
                })
                summary["hands"] += phase["hands"]
                summary["target_net"] += phase["target_net"]
                summary["action_counts"].update(phase["action_counts"])
                for field in ("action_by_street", "action_by_strength"):
                    for group, counts in phase[field].items():
                        summary[field].setdefault(group, Counter()).update(counts)
        return {
            "phases": {
                name: {
                    "hands": summary["hands"],
                    "target_net": summary["target_net"],
                    "target_ev_per_hand": (
                        summary["target_net"] / summary["hands"]
                        if summary["hands"] else 0.0
                    ),
                    "action_counts": dict(summary["action_counts"]),
                    "action_by_street": {
                        group: dict(counts)
                        for group, counts in sorted(summary["action_by_street"].items())
                    },
                    "action_by_strength": {
                        group: dict(counts)
                        for group, counts in sorted(summary["action_by_strength"].items())
                    },
                }
                for name, summary in sorted(phases.items())
            },
            "parameter_snapshots": parameter_snapshots,
        }

    def aggregate_fixed_opponents(result: dict) -> dict:
        profiles = {}
        for slot, fixed_policy in treatment_policies.items():
            action_counts: Counter[str] = Counter()
            grouped = {"action_by_street": {}, "action_by_strength": {}}
            for row in result["runs"]:
                profile = row["fixed_opponents"][slot]
                if profile["policy"] != fixed_policy:
                    raise ValueError("fixed opponent policy differs from experiment metadata")
                action_counts.update(profile["action_counts"])
                for field in grouped:
                    for group, counts in profile[field].items():
                        grouped[field].setdefault(group, Counter()).update(counts)
            profiles[slot] = {
                "policy": fixed_policy,
                "action_counts": _counter(action_counts),
                **{
                    field: {
                        group: _counter(counts)
                        for group, counts in sorted(groups.items())
                    }
                    for field, groups in grouped.items()
                },
            }
        return profiles

    result = {
        "baseline": baseline["label"],
        "treatment": treatment["label"],
        "target_agent": baseline["target_agent"],
        "adaptive_target": baseline["adaptive_target"],
        "fixed_strategy": treatment["policy"],
        "fixed_policies": treatment_policies,
        "split": baseline["split"],
        "seeds": baseline["seeds"],
        "hands_per_seed": baseline["hands"],
        "opponents": baseline["opponents"],
        "overall": summary(overall),
        "mixes": [
            {
                "mix_index": mix_index,
                "opponents": baseline["opponents"][mix_index],
                **summary(values),
            }
            for mix_index, values in mix_differences.items()
        ],
        "target_action_counts_without_policy": aggregate_action_counts(
            baseline, "target_action_counts"
        ),
        "target_action_counts_with_policy": aggregate_action_counts(
            treatment, "target_action_counts"
        ),
        "target_action_by_street_without_policy": aggregate_nested_counts(
            baseline, "target_action_by_street"
        ),
        "target_action_by_street_with_policy": aggregate_nested_counts(
            treatment, "target_action_by_street"
        ),
        "target_action_by_strength_without_policy": aggregate_nested_counts(
            baseline, "target_action_by_strength"
        ),
        "target_action_by_strength_with_policy": aggregate_nested_counts(
            treatment, "target_action_by_strength"
        ),
        "fixed_opponent_action_counts": aggregate_action_counts(
            treatment, "fixed_action_counts"
        ),
        "fixed_opponent_action_by_street": aggregate_nested_counts(
            treatment, "fixed_action_by_street"
        ),
        "target_adaptation_without_policy": aggregate_adaptation(baseline),
        "target_adaptation_with_policy": aggregate_adaptation(treatment),
        "acceptance": "insufficient",
        "interpretation": (
            "Behavior and paired returns are descriptive; a different action "
            "distribution or positive return is not by itself a strength claim."
        ),
    }
    if "fixed_opponents" in treatment["runs"][0]:
        result["fixed_opponents"] = aggregate_fixed_opponents(treatment)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--plan", type=Path, required=True)
    run_parser.add_argument("--split", choices=("development", "test"), required=True)
    run_parser.add_argument("--target-agent", required=True)
    policy_group = run_parser.add_mutually_exclusive_group()
    policy_group.add_argument("--policy", choices=STRATEGY_KEYS)
    policy_group.add_argument(
        "--opponent-policy", nargs=2, action="append", metavar=("SLOT", "POLICY"),
        help="replace a zero-based opponent slot with a fixed policy (repeatable)",
    )
    run_parser.add_argument("--label", required=True)
    run_parser.add_argument("--opponent-slot", type=int, default=0)
    run_parser.add_argument("--adaptive-target", action="store_true")
    run_parser.add_argument("--search-iterations", type=int, default=120)
    run_parser.add_argument("--equity-samples", type=int, default=60)
    run_parser.add_argument("--adapt-window", type=int, default=8)
    run_parser.add_argument("--capture-decisions", type=int, default=4)
    run_parser.add_argument("--output", type=Path, required=True)
    compare_parser = commands.add_parser("compare")
    compare_parser.add_argument("--baseline", type=Path, required=True)
    compare_parser.add_argument("--treatment", type=Path, required=True)
    compare_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        policies = None
        if args.opponent_policy:
            policies = {}
            for slot_text, fixed_policy in args.opponent_policy:
                try:
                    slot = int(slot_text)
                except ValueError:
                    parser.error(f"opponent slot must be an integer: {slot_text}")
                if not 0 <= slot < 3:
                    parser.error(f"opponent slot must be 0, 1, or 2: {slot}")
                if slot in policies:
                    parser.error(f"duplicate fixed opponent slot: {slot}")
                if fixed_policy not in STRATEGY_KEYS:
                    parser.error(f"unsupported fixed strategy: {fixed_policy}")
                policies[slot] = fixed_policy
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        result = run_fixed_strategy(
            plan,
            args.split,
            args.target_agent,
            args.policy,
            args.label,
            args.opponent_slot,
            args.adaptive_target,
            args.search_iterations,
            args.equity_samples,
            args.adapt_window,
            args.capture_decisions,
            opponent_policies=policies,
        )
    else:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        treatment = json.loads(args.treatment.read_text(encoding="utf-8"))
        result = compare_fixed_strategy(baseline, treatment)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
