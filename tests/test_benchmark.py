"""Cok tohumlu karsilastirma sozlesmesi."""

import pytest

from poker.match.benchmark import benchmark_agents
from poker.match.metrics import confidence_interval_95


def test_multiseed_reports_independent_runs_and_seed_level_interval():
    kwargs = {
        "variant": "kuhn",
        "agents": ["opponent_model", "bandit"],
        "opponents": ["random"],
        "seeds": [4, 17, 93],
        "hands": 20,
    }
    report = benchmark_agents(**kwargs)
    assert report == benchmark_agents(**kwargs)
    assert len(report["results"]) == 2
    for result in report["results"]:
        values = [run["ev_per_hand"] for run in result["runs"]]
        assert [run["seed"] for run in result["runs"]] == kwargs["seeds"]
        assert result["mean_ev_per_hand"] == pytest.approx(sum(values) / len(values))
        assert result["ci95_per_hand"] == pytest.approx(confidence_interval_95(values))


@pytest.mark.parametrize(
    ("seeds", "hands", "iterations"),
    [([1], 10, 10), ([1, 1], 10, 10), ([1, 2], 3, 10), ([1, 2], 10, 0)],
)
def test_multiseed_rejects_invalid_experiment_parameters(seeds, hands, iterations):
    with pytest.raises(ValueError):
        benchmark_agents("kuhn", ["random"], ["heuristic"], seeds, hands, iterations)


def test_multiseed_rejects_unsupported_agents_before_starting():
    with pytest.raises(ValueError, match="epsilon_nash"):
        benchmark_agents("holdem", ["random", "epsilon_nash"], ["random"], [1, 2], 2)


def test_multiseed_starts_each_run_with_fresh_learning_agents(monkeypatch):
    import poker.match.benchmark as benchmark

    original = benchmark.create_agent
    created = []

    def create(key, variant):
        agent = original(key, variant)
        created.append(agent)
        return agent

    monkeypatch.setattr(benchmark, "create_agent", create)
    benchmark.benchmark_agents("kuhn", ["bandit"], ["random"], [1, 2], 4)
    assert len({id(agent) for agent in created}) == 4
    for agent in (created[0], created[2]):
        opponent_key = "seat:1" if agent.key == "opponent_model" else "random"
        learned_hands = sum(
            arm["hands"] for arm in agent.learning_summary()[opponent_key].values()
        )
        assert 0 < learned_hands <= 4


def test_multiseed_benchmark_adapts_tunable_agents(monkeypatch):
    import poker.match.benchmark as benchmark

    original = benchmark.create_agent
    created = []

    def create(key, variant):
        agent = original(key, variant)
        created.append(agent)
        return agent

    monkeypatch.setattr(benchmark, "create_agent", create)
    benchmark.benchmark_agents("holdem", ["random"], ["random"], [1, 2], 8)
    assert all(agent.bet_bias == pytest.approx(0.55) for agent in created)
