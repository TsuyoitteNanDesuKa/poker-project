"""Reproducible, paired four-player Hold'em experiments."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import platform
import random
import statistics
import subprocess
import time
from pathlib import Path

from poker.agents import agent_catalog, create_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.tuning import bind_tuner
from poker.core.cards import Card, Suit
from poker.core.engine import Deal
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


def run_plan(
    plan: dict,
    split: str,
    agent_key: str,
    label: str,
    search_iterations: int = 120,
    equity_samples: int = 60,
    adapt_window: int = 8,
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
    seeds = plan[f"{split}_seeds"]
    runs = []
    for mix_index, mix in enumerate(plan["opponents"]):
        for seed in seeds:
            agents = [create_agent(key, "holdem") for key in [agent_key, *mix]]
            tuners = []
            for agent in agents:
                agent.set_adaptive(True)
                if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
                    agent.iterations = search_iterations
                elif isinstance(agent, EquityAgent):
                    agent.samples = equity_samples
                tuner = bind_tuner(agent)
                if tuner is not None:
                    tuner.window = adapt_window
                tuners.append(tuner)
            net = [0.0] * 4
            seats = [[0] * 4 for _ in range(4)]
            buttons = [[0] * 4 for _ in range(4)]
            permutations = [[0] * 4 for _ in PERMUTATIONS]
            target_times: list[float] = []
            trace = hashlib.sha256()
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
                _, record = play_hand(
                    HOLDEM, seated, unused_rng, deal=deal,
                    agent_rngs=rngs, decision_times=timings,
                )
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
            })
    return {
        "version": VERSION,
        "plan_sha256": _digest(plan),
        "split": split,
        "seeds": seeds,
        "hands": plan["hands"],
        "opponents": plan["opponents"],
        "agent": agent_key,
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
        {"opponents": mix, **summary(differences[index])}
        for index, mix in enumerate(baseline["opponents"])
    ]
    overall_summary = summary(overall)
    eligible = (
        baseline["split"] == "test"
        and len(baseline["seeds"]) >= 50
        and baseline["hands"] >= 1000
    )
    passed = (
        overall_summary["mean_difference"] >= 0.05
        and overall_summary["ci95"][0] > 0
        and all(mix["ci95"][0] >= -0.05 for mix in mixes)
    )
    return {
        "baseline": baseline["label"],
        "candidate": candidate["label"],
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
        "limitations": [
            "Confidence intervals are unadjusted for multiple opponent mixes.",
            "Equal seeds do not imply identical actions or learning trajectories.",
            "Attribution to the target agent assumes other source changes are controlled.",
            "Normal intervals are approximate, especially with few seeds.",
            "The fixed balanced schedule does not eliminate time-order effects.",
            "Decision timings are wall-clock observations and may vary between runs.",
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
    run_parser.add_argument("--output", type=Path, required=True)
    compare_parser = commands.add_parser("compare")
    compare_parser.add_argument("--baseline", type=Path, required=True)
    compare_parser.add_argument("--candidate", type=Path, required=True)
    compare_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        result = create_plan(args.development_seeds, args.test_seeds, args.hands, args.opponents)
    elif args.command == "run":
        result = run_plan(
            _read(args.plan), args.split, args.agent, args.label,
            args.search_iterations, args.equity_samples, args.adapt_window,
        )
    else:
        result = compare_runs(_read(args.baseline), _read(args.candidate))
    _write(args.output, result)


if __name__ == "__main__":
    main()
