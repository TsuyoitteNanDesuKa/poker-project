"""Reproducible, paired four-player Hold'em experiments."""

from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
import platform
import random
import statistics
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Literal

from poker.agents import agent_catalog, create_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.heuristic import HeuristicAgent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.tuning import bind_tuner
from poker.core.cards import Card, Suit
from poker.core.actions import Action, ActionKind
from poker.core.engine import Deal, LimitPokerState
from poker.core.games import HOLDEM
from poker.match.metrics import confidence_interval_95
from poker.match.runner import play_hand

PERMUTATIONS = tuple(itertools.permutations(range(4)))
BLOCK_SIZE = len(PERMUTATIONS) * 4
VERSION = 1


def _digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _seed(*parts: object) -> int:
    return int(_digest(parts), 16)


def _encode_deal(deal: Deal) -> dict:
    return {
        "private": [[card.rank, card.suit.value] for card in deal.private],
        "public": [[card.rank, card.suit.value] for card in deal.public],
        "button": deal.button,
    }


def _decode_deal(data: dict) -> Deal:
    return Deal(
        private=tuple(Card(rank, Suit(suit)) for rank, suit in data["private"]),
        public=tuple(Card(rank, Suit(suit)) for rank, suit in data["public"]),
        button=data["button"],
        cards_per_player=2,
        num_players=4,
    )


def create_plan(
    development_seeds: list[int],
    test_seeds: list[int],
    hands: int,
    opponents: list[list[str]],
) -> dict:
    """Create and record actual deals before either variant is run."""
    for name, seeds in (("development", development_seeds), ("test", test_seeds)):
        if len(seeds) < 2 or len(set(seeds)) != len(seeds):
            raise ValueError(f"{name} requires at least two distinct seeds")
        if any(not isinstance(seed, int) or isinstance(seed, bool) for seed in seeds):
            raise ValueError("seeds must be integers")
    if set(development_seeds) & set(test_seeds):
        raise ValueError("development and test seeds must not overlap")
    if hands < BLOCK_SIZE or hands % BLOCK_SIZE:
        raise ValueError(f"hands must be a positive multiple of {BLOCK_SIZE}")
    if not opponents or any(len(mix) != 3 for mix in opponents):
        raise ValueError("each opponent mix must contain exactly three agents")
    if len({tuple(mix) for mix in opponents}) != len(opponents):
        raise ValueError("opponent mixes must be distinct")
    unknown = {key for mix in opponents for key in mix} - set(agent_catalog("holdem"))
    if unknown:
        raise ValueError(f"unsupported Hold'em agents: {sorted(unknown)}")
    deals = {}
    for seed in development_seeds + test_seeds:
        rng = random.Random(_seed("deals", seed))
        deals[str(seed)] = [
            _encode_deal(HOLDEM.initial_state(rng, button=hand % 4).deal)
            for hand in range(hands)
        ]
    return {
        "version": VERSION,
        "variant": "holdem",
        "development_seeds": development_seeds,
        "test_seeds": test_seeds,
        "hands": hands,
        "opponents": opponents,
        "deals": deals,
    }


def _validate_plan(plan: dict) -> None:
    if plan.get("version") != VERSION or plan.get("variant") != "holdem":
        raise ValueError("unsupported experiment plan")
    expected = create_plan(
        plan["development_seeds"], plan["test_seeds"], plan["hands"], plan["opponents"]
    )
    if plan != expected:
        raise ValueError("experiment plan differs from its reproducible specification")


def _p95(values: list[float]) -> float:
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def _validate_heuristic_raise_pair(agent_key: str, value: float | None) -> None:
    if value is None:
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0.0 <= value <= 1.0
    ):
        raise ValueError("heuristic raise-pair probability must be between 0 and 1")
    if agent_key != "heuristic":
        raise ValueError("heuristic raise-pair override requires the heuristic agent")


def _validate_heuristic_medium_call(agent_key: str, value: float | None) -> None:
    if value is None:
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0.0 <= value <= 1.0
    ):
        raise ValueError("heuristic medium-call probability must be between 0 and 1")
    if agent_key != "heuristic":
        raise ValueError("heuristic medium-call override requires the heuristic agent")


def _validate_heuristic_price_sensitive_medium_call(
    agent_key: str, value: bool
) -> None:
    if not isinstance(value, bool):
        raise ValueError("heuristic price-sensitive medium-call setting must be a boolean")
    if value and agent_key != "heuristic":
        raise ValueError("heuristic price-sensitive medium-call setting requires the heuristic agent")


def _validate_heuristic_late_position_medium_raise(
    agent_key: str, value: bool
) -> None:
    if not isinstance(value, bool):
        raise ValueError("heuristic late-position medium-raise setting must be a boolean")
    if value and agent_key != "heuristic":
        raise ValueError("heuristic late-position medium-raise setting requires the heuristic agent")


def _validate_heuristic_board_pair_medium_raise(agent_key: str, value: bool) -> None:
    if not isinstance(value, bool):
        raise ValueError("heuristic board-pair medium-raise setting must be a boolean")
    if value and agent_key != "heuristic":
        raise ValueError("heuristic board-pair medium-raise setting requires the heuristic agent")


def _validate_mcts_time_budget(agent_key: str, value: float | None) -> None:
    if value is None:
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError("MCTS time budget must be a positive finite number of milliseconds")
    if agent_key != "mcts":
        raise ValueError("MCTS time budget requires the mcts agent")


def _validate_mcts_selection_policy(agent_key: str, value: str) -> None:
    if value not in ("coalition", "max_n"):
        raise ValueError(f"unknown MCTS selection policy: {value}")
    if value == "max_n" and agent_key != "mcts":
        raise ValueError("MCTS max-n selection requires the mcts agent")


def _configure_agent(
    key: str, search_iterations: int, equity_samples: int,
    mcts_rollout: Literal["random", "heuristic"] = "random",
    heuristic_call_equity_samples: int = 0,
    heuristic_raise_pair: float | None = None,
    heuristic_medium_call: float | None = None,
    heuristic_price_sensitive_medium_call: bool = False,
    heuristic_late_position_medium_raise: bool = False,
    heuristic_board_pair_medium_raise: bool = False,
    mcts_time_budget_ms: float | None = None,
    mcts_selection_policy: Literal["coalition", "max_n"] = "coalition",
):
    if mcts_rollout not in ("random", "heuristic"):
        raise ValueError(f"unknown MCTS rollout policy: {mcts_rollout}")
    if key != "mcts" and mcts_rollout != "random":
        raise ValueError("MCTS rollout policy requires the mcts agent")
    if (
        not isinstance(heuristic_call_equity_samples, int)
        or isinstance(heuristic_call_equity_samples, bool)
        or heuristic_call_equity_samples < 0
    ):
        raise ValueError("heuristic call-equity samples must be non-negative")
    if heuristic_call_equity_samples and key != "heuristic":
        raise ValueError("heuristic call-equity filter requires the heuristic agent")
    _validate_heuristic_raise_pair(key, heuristic_raise_pair)
    _validate_heuristic_medium_call(key, heuristic_medium_call)
    _validate_heuristic_price_sensitive_medium_call(
        key, heuristic_price_sensitive_medium_call
    )
    _validate_heuristic_late_position_medium_raise(
        key, heuristic_late_position_medium_raise
    )
    _validate_heuristic_board_pair_medium_raise(key, heuristic_board_pair_medium_raise)
    _validate_mcts_time_budget(key, mcts_time_budget_ms)
    _validate_mcts_selection_policy(key, mcts_selection_policy)
    agent = create_agent(key, "holdem")
    agent.set_adaptive(True)
    if isinstance(agent, HeuristicAgent):
        agent.call_equity_samples = heuristic_call_equity_samples
        if heuristic_raise_pair is not None:
            agent.profile = replace(agent.profile, raise_pair=heuristic_raise_pair)
        if heuristic_medium_call is not None:
            calls = list(agent.profile.call)
            calls[1] = heuristic_medium_call
            agent.profile = replace(agent.profile, call=tuple(calls))
        agent.price_sensitive_medium_call = heuristic_price_sensitive_medium_call
        agent.late_position_medium_raise = heuristic_late_position_medium_raise
        agent.board_pair_medium_raise = heuristic_board_pair_medium_raise
    if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
        agent.iterations = search_iterations
        if isinstance(agent, MCTSAgent):
            agent.rollout_policy = mcts_rollout
            agent.time_budget_ms = mcts_time_budget_ms
            agent.selection_policy = mcts_selection_policy
    elif isinstance(agent, EquityAgent):
        agent.samples = equity_samples
    tuner = bind_tuner(agent)
    return agent, tuner


def _source() -> dict:
    root = Path(__file__).resolve().parents[3]

    def git(*args: str) -> bytes:
        return subprocess.check_output(
            ["git", *args], cwd=root, stderr=subprocess.DEVNULL
        )

    return {
        "commit": git("rev-parse", "HEAD").decode("ascii").strip(),
        "diff_sha256": hashlib.sha256(git("diff", "--binary", "HEAD")).hexdigest(),
        "python_source_sha256": _digest({
            str(path.relative_to(root)).replace("\\", "/"): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in sorted((root / "src" / "poker").rglob("*.py"))
        }),
    }


def digest(value: object) -> str:
    """Return a stable digest for a JSON-serializable experiment value."""
    return _digest(value)


def seed_for(*parts: object) -> int:
    """Derive a deterministic random seed from stable experiment identifiers."""
    return _seed(*parts)


def decode_deal(data: dict) -> Deal:
    """Decode a deal previously produced by an experiment plan."""
    return _decode_deal(data)


def validate_plan(plan: dict) -> None:
    """Validate a plan against its deterministic deal and metadata specification."""
    _validate_plan(plan)


def source_metadata() -> dict:
    """Describe the source revision and working-tree implementation used."""
    return _source()


def run_plan(
    plan: dict,
    split: str,
    agent_key: str,
    label: str,
    search_iterations: int = 120,
    equity_samples: int = 60,
    adapt_window: int = 8,
    capture_decisions: int = 0,
    mcts_rollout: Literal["random", "heuristic"] = "random",
    heuristic_call_equity_samples: int = 0,
    heuristic_raise_pair: float | None = None,
    heuristic_medium_call: float | None = None,
    heuristic_price_sensitive_medium_call: bool = False,
    heuristic_late_position_medium_raise: bool = False,
    heuristic_board_pair_medium_raise: bool = False,
    mcts_time_budget_ms: float | None = None,
    mcts_selection_policy: Literal["coalition", "max_n"] = "coalition",
) -> dict:
    """Run one variant; identical plans supply identical deals and role RNGs."""
    _validate_plan(plan)
    if split not in ("development", "test"):
        raise ValueError("split must be development or test")
    if agent_key not in agent_catalog("holdem"):
        raise ValueError(f"unsupported Hold'em agent: {agent_key}")
    if not label.strip():
        raise ValueError("label must not be empty")
    if search_iterations < 1 or equity_samples < 1 or adapt_window < 2:
        raise ValueError("invalid agent budget or adaptation window")
    if capture_decisions < 0:
        raise ValueError("capture_decisions cannot be negative")
    if mcts_rollout not in ("random", "heuristic"):
        raise ValueError(f"unknown MCTS rollout policy: {mcts_rollout}")
    if agent_key != "mcts" and mcts_rollout != "random":
        raise ValueError("MCTS rollout policy requires the mcts agent")
    if (
        not isinstance(heuristic_call_equity_samples, int)
        or isinstance(heuristic_call_equity_samples, bool)
        or heuristic_call_equity_samples < 0
    ):
        raise ValueError("heuristic call-equity samples must be non-negative")
    if heuristic_call_equity_samples and agent_key != "heuristic":
        raise ValueError("heuristic call-equity filter requires the heuristic agent")
    _validate_heuristic_raise_pair(agent_key, heuristic_raise_pair)
    _validate_heuristic_medium_call(agent_key, heuristic_medium_call)
    _validate_heuristic_price_sensitive_medium_call(
        agent_key, heuristic_price_sensitive_medium_call
    )
    _validate_heuristic_late_position_medium_raise(
        agent_key, heuristic_late_position_medium_raise
    )
    _validate_heuristic_board_pair_medium_raise(agent_key, heuristic_board_pair_medium_raise)
    _validate_mcts_time_budget(agent_key, mcts_time_budget_ms)
    _validate_mcts_selection_policy(agent_key, mcts_selection_policy)
    if mcts_time_budget_ms is not None and capture_decisions:
        raise ValueError("timed MCTS decisions cannot be captured for deterministic replay")
    seeds = plan[f"{split}_seeds"]
    runs = []
    for mix_index, mix in enumerate(plan["opponents"]):
        for seed in seeds:
            configured = [
                _configure_agent(
                    key, search_iterations, equity_samples,
                    mcts_rollout if role == 0 else "random",
                    heuristic_call_equity_samples if role == 0 else 0,
                    heuristic_raise_pair if role == 0 else None,
                    heuristic_medium_call if role == 0 else None,
                    heuristic_price_sensitive_medium_call if role == 0 else False,
                    heuristic_late_position_medium_raise if role == 0 else False,
                    heuristic_board_pair_medium_raise if role == 0 else False,
                    mcts_time_budget_ms if role == 0 else None,
                    mcts_selection_policy if role == 0 else "coalition",
                )
                for role, key in enumerate([agent_key, *mix])
            ]
            agents = [item[0] for item in configured]
            tuners = [item[1] for item in configured]
            for tuner in tuners:
                if tuner is not None:
                    tuner.window = adapt_window
            net = [0.0] * 4
            seats = [[0] * 4 for _ in range(4)]
            buttons = [[0] * 4 for _ in range(4)]
            permutations = [[0] * 4 for _ in PERMUTATIONS]
            target_times: list[float] = []
            trace = hashlib.sha256()
            scenarios = []
            unused_rng = random.Random(0)
            started = time.perf_counter()
            for hand, encoded in enumerate(plan["deals"][str(seed)]):
                deal = _decode_deal(encoded)
                permutation_index = (hand // 4) % len(PERMUTATIONS)
                order = PERMUTATIONS[permutation_index]
                permutations[permutation_index][deal.button] += 1
                seated = tuple(agents[role] for role in order)
                rngs = tuple(
                    random.Random(_seed("agent", seed, mix_index, hand, role))
                    for role in order
                )
                timings: list[list[float]] = [[] for _ in range(4)]
                target_seat = order.index(0)

                def capture(state: LimitPokerState, player: int, rng: random.Random) -> None:
                    if player != target_seat or len(scenarios) >= capture_decisions:
                        return
                    scenarios.append({
                        "mix_index": mix_index,
                        "seed": seed,
                        "hand": hand,
                        "player": player,
                        "deal": encoded,
                        "history": [[action.kind.value, action.amount] for action in state.history],
                        "rng": rng.getstate(),
                        "agent_state": copy.deepcopy(agents[0].persistence_state()),
                        "tuner_state": (
                            copy.deepcopy(tuners[0].persistence_state())
                            if tuners[0] is not None else None
                        ),
                    })

                previous_count = len(scenarios)
                _, record = play_hand(
                    HOLDEM, seated, unused_rng, deal=deal,
                    agent_rngs=rngs, decision_times=timings,
                    decision_observer=capture if capture_decisions else None,
                )
                for scenario in scenarios[previous_count:]:
                    scenario["original_action"] = record.actions[len(scenario["history"])]["action"]
                trace.update(json.dumps(
                    [record.actions, record.returns], sort_keys=True
                ).encode("utf-8"))
                for seat, role in enumerate(order):
                    value = record.returns[seat]
                    net[role] += value
                    seats[role][seat] += 1
                    buttons[role][(seat - deal.button) % 4] += 1
                    if role == 0:
                        target_times.extend(timings[seat])
                    if tuners[role] is not None:
                        tuners[role].observe(value)
            runs.append({
                "mix_index": mix_index,
                "seed": seed,
                "net": net,
                "ev_per_hand": net[0] / plan["hands"],
                "seat_counts": seats,
                "relative_button_counts": buttons,
                "permutation_button_counts": permutations,
                "trace_sha256": trace.hexdigest(),
                "elapsed_seconds": time.perf_counter() - started,
                "decisions": len(target_times),
                "mean_decision_ms": statistics.fmean(target_times) * 1000,
                "p95_decision_ms": _p95(target_times) * 1000,
                "scenarios": scenarios,
            })
            if mcts_time_budget_ms is not None:
                target = agents[0]
                if not isinstance(target, MCTSAgent):
                    raise TypeError("timed MCTS experiment did not create an MCTS agent")
                runs[-1]["timed_iterations"] = target.timed_iterations
                runs[-1]["timed_decisions"] = target.timed_decisions
                runs[-1]["decisions_over_budget"] = sum(
                    elapsed * 1000 > mcts_time_budget_ms for elapsed in target_times
                )
    return {
        "version": VERSION,
        "plan_sha256": _digest(plan),
        "split": split,
        "seeds": seeds,
        "hands": plan["hands"],
        "opponents": plan["opponents"],
        "agent": agent_key,
        "mcts_rollout": mcts_rollout,
        "mcts_time_budget_ms": mcts_time_budget_ms,
        "mcts_selection_policy": mcts_selection_policy,
        "heuristic_call_equity_samples": heuristic_call_equity_samples,
        "heuristic_raise_pair": heuristic_raise_pair,
        "heuristic_medium_call": heuristic_medium_call,
        "heuristic_price_sensitive_medium_call": heuristic_price_sensitive_medium_call,
        "heuristic_late_position_medium_raise": heuristic_late_position_medium_raise,
        "heuristic_board_pair_medium_raise": heuristic_board_pair_medium_raise,
        "label": label,
        "budgets": {
            "search_iterations": search_iterations,
            "equity_samples": equity_samples,
            "adapt_window": adapt_window,
        },
        "source": _source(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "runs": runs,
    }


def compare_runs(baseline: dict, candidate: dict) -> dict:
    """Compare paired seed-level returns, preserving uncertainty by opponent mix."""
    for key in (
        "version", "plan_sha256", "split", "seeds", "hands", "opponents",
        "budgets", "python",
    ):
        if baseline[key] != candidate[key]:
            raise ValueError(f"experiment mismatch: {key}")
    if baseline.get("mcts_time_budget_ms") != candidate.get("mcts_time_budget_ms"):
        raise ValueError("experiment mismatch: mcts_time_budget_ms")
    if baseline["version"] != VERSION:
        raise ValueError("unsupported result version")
    expected = {
        (mix_index, seed)
        for mix_index in range(len(baseline["opponents"]))
        for seed in baseline["seeds"]
    }
    indexed = []
    for result in (baseline, candidate):
        rows = {(row["mix_index"], row["seed"]): row for row in result["runs"]}
        if len(rows) != len(result["runs"]) or set(rows) != expected:
            raise ValueError("missing or duplicate experiment runs")
        for row in rows.values():
            if (
                row["seat_counts"] != [[result["hands"] // 4] * 4] * 4
                or row["relative_button_counts"] != [[result["hands"] // 4] * 4] * 4
                or row["permutation_button_counts"]
                != [[result["hands"] // BLOCK_SIZE] * 4] * len(PERMUTATIONS)
            ):
                raise ValueError("experiment balance counts are invalid")
            if (
                len(row["net"]) != 4
                or not all(math.isfinite(value) for value in row["net"])
                or not math.isclose(sum(row["net"]), 0, abs_tol=1e-8)
                or not math.isclose(
                    row["ev_per_hand"], row["net"][0] / result["hands"], abs_tol=1e-12
                )
                or row["decisions"] < 1
            ):
                raise ValueError("invalid experiment result")
        indexed.append(rows)
    differences = {}
    for mix_index in range(len(baseline["opponents"])):
        values = [
            indexed[1][mix_index, seed]["ev_per_hand"]
            - indexed[0][mix_index, seed]["ev_per_hand"]
            for seed in baseline["seeds"]
        ]
        differences[mix_index] = values
    overall = [
        statistics.fmean(differences[mix][index] for mix in differences)
        for index in range(len(baseline["seeds"]))
    ]

    def summary(values: list[float]) -> dict:
        return {
            "mean_difference": statistics.fmean(values),
            "variance": statistics.variance(values),
            "ci95": list(confidence_interval_95(values)),
        }

    def costs(result: dict) -> dict:
        rows = result["runs"]
        decisions = sum(row["decisions"] for row in rows)
        return {
            "total_elapsed_seconds": sum(row["elapsed_seconds"] for row in rows),
            "decisions": decisions,
            "mean_decision_ms": sum(
                row["mean_decision_ms"] * row["decisions"] for row in rows
            ) / decisions,
            "median_seed_p95_decision_ms": statistics.median(
                row["p95_decision_ms"] for row in rows
            ),
        }

    mixes = [
        {
            "opponents": mix,
            **summary(differences[index]),
            "paired_differences": differences[index],
        }
        for index, mix in enumerate(baseline["opponents"])
    ]
    overall_summary = summary(overall)
    overall_summary["paired_differences"] = overall
    eligible = (
        baseline["split"] == "test"
        and len(baseline["seeds"]) >= 50
        and baseline["hands"] >= 1000
        and baseline["agent"] == candidate["agent"]
        and baseline.get("mcts_time_budget_ms") is None
    )
    passed = (
        overall_summary["mean_difference"] >= 0.05
        and overall_summary["ci95"][0] > 0
        and all(mix["ci95"][0] >= -0.05 for mix in mixes)
    )
    return {
        "baseline": baseline["label"],
        "candidate": candidate["label"],
        "baseline_mcts_rollout": baseline.get("mcts_rollout", "random"),
        "candidate_mcts_rollout": candidate.get("mcts_rollout", "random"),
        "baseline_mcts_selection_policy": baseline.get(
            "mcts_selection_policy", "coalition"
        ),
        "candidate_mcts_selection_policy": candidate.get(
            "mcts_selection_policy", "coalition"
        ),
        "mcts_time_budget_ms": baseline.get("mcts_time_budget_ms"),
        "baseline_heuristic_call_equity_samples": baseline.get(
            "heuristic_call_equity_samples", 0
        ),
        "candidate_heuristic_call_equity_samples": candidate.get(
            "heuristic_call_equity_samples", 0
        ),
        "baseline_heuristic_raise_pair": baseline.get("heuristic_raise_pair"),
        "candidate_heuristic_raise_pair": candidate.get("heuristic_raise_pair"),
        "baseline_heuristic_medium_call": baseline.get("heuristic_medium_call"),
        "candidate_heuristic_medium_call": candidate.get("heuristic_medium_call"),
        "baseline_heuristic_price_sensitive_medium_call": baseline.get(
            "heuristic_price_sensitive_medium_call", False
        ),
        "candidate_heuristic_price_sensitive_medium_call": candidate.get(
            "heuristic_price_sensitive_medium_call", False
        ),
        "baseline_heuristic_late_position_medium_raise": baseline.get(
            "heuristic_late_position_medium_raise", False
        ),
        "candidate_heuristic_late_position_medium_raise": candidate.get(
            "heuristic_late_position_medium_raise", False
        ),
        "baseline_heuristic_board_pair_medium_raise": baseline.get(
            "heuristic_board_pair_medium_raise", False
        ),
        "candidate_heuristic_board_pair_medium_raise": candidate.get(
            "heuristic_board_pair_medium_raise", False
        ),
        "split": baseline["split"],
        "seeds": baseline["seeds"],
        "hands": baseline["hands"],
        "baseline_source": baseline["source"],
        "candidate_source": candidate["source"],
        "confidence_method": "normal approximation on paired seed means",
        "overall": overall_summary,
        "mixes": mixes,
        "baseline_cost": costs(baseline),
        "candidate_cost": costs(candidate),
        "acceptance": "pass" if eligible and passed else "fail" if eligible else "insufficient",
        "acceptance_requirements": {
            "test_split": baseline["split"] == "test",
            "at_least_50_seeds": len(baseline["seeds"]) >= 50,
            "at_least_1000_hands": baseline["hands"] >= 1000,
            "same_agent_key": baseline["agent"] == candidate["agent"],
            "deterministic_iteration_budget": baseline.get("mcts_time_budget_ms") is None,
        },
        "limitations": [
            "Confidence intervals are unadjusted for multiple opponent mixes.",
            "Equal seeds do not imply identical actions or learning trajectories.",
            "Attribution to the target agent assumes other source changes are controlled.",
            "Normal intervals are approximate, especially with few seeds.",
            "The fixed balanced schedule does not eliminate time-order effects.",
            "Different agent types are exploratory comparisons, not version acceptance.",
            "Decision timings are wall-clock observations and may vary between runs.",
            "Timed searches depend on system load and are not eligible for deterministic acceptance.",
        ],
    }


def replay_decisions(
    result: dict, agent_key: str, label: str, state_mode: str = "captured",
    mcts_rollout: Literal["random", "heuristic"] | None = None,
    heuristic_call_equity_samples: int | None = None,
    heuristic_raise_pair: float | None = None,
    heuristic_medium_call: float | None = None,
    heuristic_price_sensitive_medium_call: bool | None = None,
    heuristic_late_position_medium_raise: bool | None = None,
    heuristic_board_pair_medium_raise: bool | None = None,
    mcts_selection_policy: Literal["coalition", "max_n"] | None = None,
) -> dict:
    """Evaluate captured decisions with restored or fresh agent state."""
    if result["version"] != VERSION:
        raise ValueError("unsupported experiment result")
    if result.get("mcts_time_budget_ms") is not None:
        raise ValueError("timed MCTS decisions cannot be deterministically replayed")
    if mcts_selection_policy is None:
        mcts_selection_policy = (
            result.get("mcts_selection_policy", "coalition")
            if agent_key == result["agent"] else "coalition"
        )
    _validate_mcts_selection_policy(agent_key, mcts_selection_policy)
    if agent_key not in agent_catalog("holdem"):
        raise ValueError(f"unsupported Hold'em agent: {agent_key}")
    if not label.strip():
        raise ValueError("label must not be empty")
    if state_mode not in ("captured", "fresh"):
        raise ValueError("state_mode must be captured or fresh")
    if state_mode == "captured" and agent_key != result["agent"]:
        raise ValueError("captured agent state requires the same agent key")
    if heuristic_call_equity_samples is None:
        heuristic_call_equity_samples = (
            result.get("heuristic_call_equity_samples", 0)
            if agent_key == "heuristic" else 0
        )
    if (
        not isinstance(heuristic_call_equity_samples, int)
        or isinstance(heuristic_call_equity_samples, bool)
        or heuristic_call_equity_samples < 0
    ):
        raise ValueError("heuristic call-equity samples must be non-negative")
    if heuristic_call_equity_samples and agent_key != "heuristic":
        raise ValueError("heuristic call-equity filter requires the heuristic agent")
    if heuristic_raise_pair is None and agent_key == "heuristic":
        heuristic_raise_pair = result.get("heuristic_raise_pair")
    _validate_heuristic_raise_pair(agent_key, heuristic_raise_pair)
    if heuristic_medium_call is None and agent_key == "heuristic":
        heuristic_medium_call = result.get("heuristic_medium_call")
    _validate_heuristic_medium_call(agent_key, heuristic_medium_call)
    if heuristic_price_sensitive_medium_call is None:
        heuristic_price_sensitive_medium_call = (
            result.get("heuristic_price_sensitive_medium_call", False)
            if agent_key == "heuristic" else False
        )
    _validate_heuristic_price_sensitive_medium_call(
        agent_key, heuristic_price_sensitive_medium_call
    )
    if heuristic_late_position_medium_raise is None:
        heuristic_late_position_medium_raise = (
            result.get("heuristic_late_position_medium_raise", False)
            if agent_key == "heuristic" else False
        )
    _validate_heuristic_late_position_medium_raise(
        agent_key, heuristic_late_position_medium_raise
    )
    if heuristic_board_pair_medium_raise is None:
        heuristic_board_pair_medium_raise = (
            result.get("heuristic_board_pair_medium_raise", False)
            if agent_key == "heuristic" else False
        )
    _validate_heuristic_board_pair_medium_raise(agent_key, heuristic_board_pair_medium_raise)
    scenarios = [scenario for row in result["runs"] for scenario in row.get("scenarios", [])]
    if not scenarios:
        raise ValueError("no captured decisions; rerun with --capture-decisions")
    budgets = result["budgets"]
    # Version 1 results predating rollout configuration used random rollout.
    rollout = mcts_rollout
    if rollout is None:
        rollout = result.get("mcts_rollout", "random") if agent_key == "mcts" else "random"
    decisions = []
    for scenario in scenarios:
        game_state = HOLDEM.state_from_deal(
            _decode_deal(scenario["deal"]),
            tuple(Action(ActionKind(kind), amount) for kind, amount in scenario["history"]),
        )
        player = scenario["player"]
        if game_state.is_terminal or game_state.current_player() != player:
            raise ValueError("captured decision is not a valid turn")
        agent, tuner = _configure_agent(
            agent_key,
            budgets["search_iterations"],
            budgets["equity_samples"],
            rollout,
            heuristic_call_equity_samples,
            heuristic_raise_pair,
            heuristic_medium_call,
            heuristic_price_sensitive_medium_call,
            heuristic_late_position_medium_raise,
            heuristic_board_pair_medium_raise,
            None,
            mcts_selection_policy,
        )
        agent.set_opponent("table")
        if tuner is not None:
            tuner.window = budgets["adapt_window"]
        if state_mode == "captured":
            agent.restore_persistence_state(scenario["agent_state"])
            if (tuner is None) != (scenario["tuner_state"] is None):
                raise ValueError("captured tuner does not match replay agent")
            if tuner is not None:
                tuner.restore_persistence_state(scenario["tuner_state"])
        saved = scenario["rng"]
        rng = random.Random()
        rng.setstate((saved[0], tuple(saved[1]), saved[2]))
        action = agent.act(game_state, player, rng)
        if action not in game_state.legal_actions():
            raise ValueError(f"{agent_key} returned an illegal action in replay")
        decisions.append({
            "scenario_sha256": _digest(scenario),
            "action": action.code,
            "original_action": scenario["original_action"],
            "state": game_state.describe(viewer=player),
            "mix_index": scenario["mix_index"],
            "seed": scenario["seed"],
            "hand": scenario["hand"],
            "player": player,
        })
    return {
        "version": VERSION,
        "scenario_sha256": _digest(scenarios),
        "plan_sha256": result["plan_sha256"],
        "split": result["split"],
        "scenario_source": result["source"],
        "source": _source(),
        "python": platform.python_version(),
        "budgets": budgets,
        "agent": agent_key,
        "mcts_rollout": rollout,
        "mcts_selection_policy": mcts_selection_policy,
        "heuristic_call_equity_samples": heuristic_call_equity_samples,
        "heuristic_raise_pair": heuristic_raise_pair,
        "heuristic_medium_call": heuristic_medium_call,
        "heuristic_price_sensitive_medium_call": heuristic_price_sensitive_medium_call,
        "heuristic_late_position_medium_raise": heuristic_late_position_medium_raise,
        "heuristic_board_pair_medium_raise": heuristic_board_pair_medium_raise,
        "state_mode": state_mode,
        "label": label,
        "decisions": decisions,
    }


def compare_decisions(baseline: dict, candidate: dict) -> dict:
    """Report behavioral differences; a disagreement is not a correctness verdict."""
    for key in (
        "version", "scenario_sha256", "plan_sha256", "split", "budgets", "python",
        "state_mode",
    ):
        if baseline[key] != candidate[key]:
            raise ValueError(f"decision replay mismatch: {key}")
    if baseline["version"] != VERSION:
        raise ValueError("unsupported decision replay version")
    before = baseline["decisions"]
    after = candidate["decisions"]
    if not before or len(before) != len(after):
        raise ValueError("missing or unequal decision replay records")
    differences = []
    for left, right in zip(before, after, strict=True):
        for key in (
            "scenario_sha256", "state", "mix_index", "seed", "hand", "player",
            "original_action",
        ):
            if left[key] != right[key]:
                raise ValueError(f"decision scenario mismatch: {key}")
        if left["action"] != right["action"]:
            differences.append({
                "mix_index": left["mix_index"],
                "seed": left["seed"],
                "hand": left["hand"],
                "player": left["player"],
                "state": left["state"],
                "baseline_action": left["action"],
                "candidate_action": right["action"],
            })
    return {
        "baseline": baseline["label"],
        "candidate": candidate["label"],
        "baseline_agent": baseline["agent"],
        "candidate_agent": candidate["agent"],
        "baseline_mcts_rollout": baseline.get("mcts_rollout", "random"),
        "candidate_mcts_rollout": candidate.get("mcts_rollout", "random"),
        "baseline_mcts_selection_policy": baseline.get(
            "mcts_selection_policy", "coalition"
        ),
        "candidate_mcts_selection_policy": candidate.get(
            "mcts_selection_policy", "coalition"
        ),
        "baseline_heuristic_call_equity_samples": baseline.get(
            "heuristic_call_equity_samples", 0
        ),
        "candidate_heuristic_call_equity_samples": candidate.get(
            "heuristic_call_equity_samples", 0
        ),
        "baseline_heuristic_raise_pair": baseline.get("heuristic_raise_pair"),
        "candidate_heuristic_raise_pair": candidate.get("heuristic_raise_pair"),
        "baseline_heuristic_medium_call": baseline.get("heuristic_medium_call"),
        "candidate_heuristic_medium_call": candidate.get("heuristic_medium_call"),
        "baseline_heuristic_price_sensitive_medium_call": baseline.get(
            "heuristic_price_sensitive_medium_call", False
        ),
        "candidate_heuristic_price_sensitive_medium_call": candidate.get(
            "heuristic_price_sensitive_medium_call", False
        ),
        "baseline_heuristic_late_position_medium_raise": baseline.get(
            "heuristic_late_position_medium_raise", False
        ),
        "candidate_heuristic_late_position_medium_raise": candidate.get(
            "heuristic_late_position_medium_raise", False
        ),
        "baseline_heuristic_board_pair_medium_raise": baseline.get(
            "heuristic_board_pair_medium_raise", False
        ),
        "candidate_heuristic_board_pair_medium_raise": candidate.get(
            "heuristic_board_pair_medium_raise", False
        ),
        "scenario_sha256": baseline["scenario_sha256"],
        "scenario_source": baseline["scenario_source"],
        "baseline_source": baseline["source"],
        "candidate_source": candidate["source"],
        "decisions": len(before),
        "state_mode": baseline["state_mode"],
        "different_decisions": len(differences),
        "difference_rate": len(differences) / len(before),
        "differences": differences,
        "limitations": [
            (
                "Captured state is restored independently at each decision; replay is not a full match."
                if baseline["state_mode"] == "captured" else
                "Each decision starts with a fresh agent and tuner; learned table state is not replayed."
            ),
            "Captured decisions are the first target decisions per run and are not representative.",
            "Equal random generator states do not couple different algorithms' random draws.",
            "A different decision is not necessarily an error or evidence of stronger play.",
            "Both implementations can share a defect; game rules and independent oracles still apply.",
        ],
    }


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan_parser = commands.add_parser("plan")
    plan_parser.add_argument("--development-seeds", type=int, nargs="+", required=True)
    plan_parser.add_argument("--test-seeds", type=int, nargs="+", required=True)
    plan_parser.add_argument("--hands", type=int, default=1056)
    plan_parser.add_argument("--opponents", nargs=3, action="append", required=True)
    plan_parser.add_argument("--output", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--plan", type=Path, required=True)
    run_parser.add_argument("--split", choices=("development", "test"), required=True)
    run_parser.add_argument("--agent", required=True)
    run_parser.add_argument("--label", required=True)
    run_parser.add_argument("--search-iterations", type=int, default=120)
    run_parser.add_argument("--equity-samples", type=int, default=60)
    run_parser.add_argument("--adapt-window", type=int, default=8)
    run_parser.add_argument("--capture-decisions", type=int, default=0)
    run_parser.add_argument("--mcts-rollout", choices=("random", "heuristic"), default="random")
    run_parser.add_argument("--mcts-time-budget-ms", type=float)
    run_parser.add_argument(
        "--mcts-selection-policy", choices=("coalition", "max_n"), default="coalition"
    )
    run_parser.add_argument("--heuristic-call-equity-samples", type=int, default=0)
    run_parser.add_argument("--heuristic-raise-pair", type=float)
    run_parser.add_argument("--heuristic-medium-call", type=float)
    run_parser.add_argument("--heuristic-price-sensitive-medium-call", action="store_true")
    run_parser.add_argument("--heuristic-late-position-medium-raise", action="store_true")
    run_parser.add_argument("--heuristic-board-pair-medium-raise", action="store_true")
    run_parser.add_argument("--output", type=Path, required=True)
    compare_parser = commands.add_parser("compare")
    compare_parser.add_argument("--baseline", type=Path, required=True)
    compare_parser.add_argument("--candidate", type=Path, required=True)
    compare_parser.add_argument("--output", type=Path, required=True)
    replay_parser = commands.add_parser("replay-decisions")
    replay_parser.add_argument("--result", type=Path, required=True)
    replay_parser.add_argument("--agent", required=True)
    replay_parser.add_argument("--label", required=True)
    replay_parser.add_argument("--state-mode", choices=("captured", "fresh"), default="captured")
    replay_parser.add_argument("--mcts-rollout", choices=("random", "heuristic"))
    replay_parser.add_argument(
        "--mcts-selection-policy", choices=("coalition", "max_n")
    )
    replay_parser.add_argument("--heuristic-call-equity-samples", type=int)
    replay_parser.add_argument("--heuristic-raise-pair", type=float)
    replay_parser.add_argument("--heuristic-medium-call", type=float)
    replay_parser.add_argument(
        "--heuristic-price-sensitive-medium-call", action="store_true", default=None
    )
    replay_parser.add_argument(
        "--heuristic-late-position-medium-raise", action="store_true", default=None
    )
    replay_parser.add_argument(
        "--heuristic-board-pair-medium-raise", action="store_true", default=None
    )
    replay_parser.add_argument("--output", type=Path, required=True)
    decisions_parser = commands.add_parser("compare-decisions")
    decisions_parser.add_argument("--baseline", type=Path, required=True)
    decisions_parser.add_argument("--candidate", type=Path, required=True)
    decisions_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        result = create_plan(args.development_seeds, args.test_seeds, args.hands, args.opponents)
    elif args.command == "run":
        result = run_plan(
            _read(args.plan), args.split, args.agent, args.label,
            args.search_iterations, args.equity_samples, args.adapt_window,
            args.capture_decisions,
            args.mcts_rollout,
            args.heuristic_call_equity_samples,
            args.heuristic_raise_pair,
            args.heuristic_medium_call,
            args.heuristic_price_sensitive_medium_call,
            args.heuristic_late_position_medium_raise,
            args.heuristic_board_pair_medium_raise,
            args.mcts_time_budget_ms,
            args.mcts_selection_policy,
        )
    elif args.command == "compare":
        result = compare_runs(_read(args.baseline), _read(args.candidate))
    elif args.command == "replay-decisions":
        result = replay_decisions(
            _read(args.result), args.agent, args.label, args.state_mode,
            args.mcts_rollout, args.heuristic_call_equity_samples,
            args.heuristic_raise_pair, args.heuristic_medium_call,
            args.heuristic_price_sensitive_medium_call,
            args.heuristic_late_position_medium_raise,
            args.heuristic_board_pair_medium_raise,
            args.mcts_selection_policy,
        )
    else:
        result = compare_decisions(_read(args.baseline), _read(args.candidate))
    _write(args.output, result)


if __name__ == "__main__":
    main()
