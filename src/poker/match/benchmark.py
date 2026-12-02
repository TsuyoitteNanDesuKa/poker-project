"""Cok tohumlu, bagimsiz maclarla ajan performansi olcumu."""

from __future__ import annotations

import argparse
import json
import statistics
from collections.abc import Sequence

from poker.agents import agent_catalog, create_agent
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.core.games import get_game
from poker.match.metrics import confidence_interval_95
from poker.match.runner import play_match

DEFAULT_AGENTS = (
    "tight_passive",
    "loose_aggressive",
    "epsilon_nash",
    "opponent_model",
    "ismcts",
    "bandit",
)
DEFAULT_OPPONENTS = ("random", "heuristic")


def benchmark_agents(
    variant: str,
    agents: Sequence[str],
    opponents: Sequence[str],
    seeds: Sequence[int],
    hands: int,
    search_iterations: int = 120,
) -> dict:
    """Her tohumda yeni ajanlarla mac oynar; GA tohum ortalamalarindan hesaplanir."""
    if not agents or not opponents:
        raise ValueError("en az bir ajan ve rakip gerekli")
    if len(set(agents)) != len(agents) or len(set(opponents)) != len(opponents):
        raise ValueError("ajan ve rakip listelerinde tekrar olmamali")
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("en az iki farkli tohum gerekli")
    if hands < 2 or hands % 2:
        raise ValueError("koltuk dengesi icin el sayisi en az 2 ve cift olmali")
    if search_iterations < 1:
        raise ValueError("arama iterasyon sayisi pozitif olmali")

    game = get_game(variant)
    unknown = (set(agents) | set(opponents)) - set(agent_catalog(variant))
    if unknown:
        raise ValueError(f"{variant} icin kullanilamayan ajanlar: {sorted(unknown)}")
    results = []
    for agent_key in agents:
        for opponent_key in opponents:
            runs = []
            for seed in seeds:
                agent = create_agent(agent_key, variant)
                opponent = create_agent(opponent_key, variant)
                for participant in (agent, opponent):
                    if isinstance(participant, (MCTSAgent, InformationSetMCTSAgent)):
                        participant.iterations = search_iterations
                report = play_match(
                    game, agent, opponent, hands=hands, seed=seed,
                    keep_samples=0, adaptive=True,
                )
                runs.append({"seed": seed, "ev_per_hand": report.ev_per_hand["a"]})
            values = [run["ev_per_hand"] for run in runs]
            low, high = confidence_interval_95(values)
            results.append({
                "agent": agent_key,
                "opponent": opponent_key,
                "runs": runs,
                "mean_ev_per_hand": statistics.fmean(values),
                "ci95_per_hand": [low, high],
            })
    return {
        "variant": variant,
        "hands_per_seed": hands,
        "seeds": list(seeds),
        "search_iterations": search_iterations,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ajanlari bagimsiz tohumlarla karsilastir")
    parser.add_argument("--variant", choices=("kuhn", "leduc", "holdem"), default="kuhn")
    parser.add_argument("--agents", nargs="+", default=list(DEFAULT_AGENTS))
    parser.add_argument("--opponents", nargs="+", default=list(DEFAULT_OPPONENTS))
    parser.add_argument("--seeds", nargs="+", type=int, default=list(range(8)))
    parser.add_argument("--hands", type=int, default=100)
    parser.add_argument("--search-iterations", type=int, default=120)
    args = parser.parse_args()
    result = benchmark_agents(
        args.variant, args.agents, args.opponents, args.seeds, args.hands, args.search_iterations
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
