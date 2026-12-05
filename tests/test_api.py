"""Web katmani testleri (sozlesme / API testleri)."""

from __future__ import annotations

import json
from importlib import import_module
import shutil
import sqlite3

import pytest
from fastapi.testclient import TestClient

from poker.api.app import app
from poker.api.sessions import SessionStore

api_module = import_module("poker.api.app")


@pytest.fixture()
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(api_module, "store", SessionStore(tmp_path / "sessions.sqlite3"))
    return TestClient(app)


def test_config_lists_variants_and_agents(client: TestClient):
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.json()
    assert {v["key"] for v in body["variants"]} == {"holdem"}
    assert {a["key"] for a in body["agents"]} == {
        "random",
        "heuristic",
        "tight_passive",
        "loose_aggressive",
        "opponent_model",
        "bandit",
        "contextual_bandit",
        "mcts",
        "ismcts",
        "equity",
        "supervised_tree",
    }
    assert set(body["variants"][0]["agents"]) == {a["key"] for a in body["agents"]}

    variants = {v["key"]: v for v in body["variants"]}
    assert variants["holdem"]["rules"]["num_deals"] is None  # numaralandirilamaz
    assert variants["holdem"]["rules"]["num_players"] == 4
    assert "cfr" not in variants["holdem"]["agents"]
    assert "epsilon_nash" not in variants["holdem"]["agents"]
    assert {
        "tight_passive", "loose_aggressive", "opponent_model", "bandit",
        "contextual_bandit", "ismcts",
    } <= set(
        variants["holdem"]["agents"]
    )


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_session_can_be_created_and_viewed(client: TestClient):
    created = client.post(
        "/api/session",
        json={"variant": "holdem", "agent_key": "heuristic", "human_seat": 0, "seed": 5},
    )
    assert created.status_code == 200
    session = created.json()
    assert session["variant"] == "holdem"
    assert session["human_seat"] == 0
    assert session["state"]["current_player"] == 0  # AI pas gecip insana sira gelir
    assert len(session["opponents"]) == 3
    assert len(session["state"]["private"]) == 4

    fetched = client.get(f"/api/session/{session['session_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["session_id"] == session["session_id"]


def test_legacy_supervised_tree_session_without_model_metadata_restores(tmp_path):
    store = SessionStore(tmp_path / "legacy.sqlite3")
    session = store.create(
        "holdem",
        agent_keys=["supervised_tree", "random", "random"],
        seed=821,
    )
    with sqlite3.connect(store.path) as connection:
        payload = connection.execute(
            "SELECT payload FROM sessions WHERE id = ?", (session.id,)
        ).fetchone()[0]
        data = json.loads(payload)
        data["agents"]["1"]["state"] = {}
        connection.execute(
            "UPDATE sessions SET payload = ? WHERE id = ?",
            (json.dumps(data), session.id),
        )

    restored = store.get(session.id)
    assert restored.view() == session.view()
    assert restored.agents[1].persistence_state()["model_id"] == "supervised-holdem-tree-v1"


def test_nonterminal_api_views_hide_opponent_and_future_cards(client, monkeypatch):
    import poker.api.sessions as sessions
    from poker.agents.random_agent import RandomAgent
    from poker.core.actions import ActionKind

    class PassiveAgent(RandomAgent):
        def act(self, state, player, rng):
            return next(
                action for action in state.legal_actions()
                if action.kind in (ActionKind.CHECK, ActionKind.CALL)
            )

    monkeypatch.setattr(sessions, "create_agent", lambda key, variant: PassiveAgent())
    response = client.post(
        "/api/session", json={"agent_key": "random", "human_seat": 0, "seed": 0}
    )
    assert response.status_code == 200
    view = response.json()
    session_id = view["session_id"]
    streets = set()
    while not view["state"]["is_terminal"]:
        state = view["state"]
        streets.add(state["round_index"])
        assert state["private"][0] == [
            {"rank": card.rank, "label": card.label, "suit": card.suit.value}
            for card in api_module.store.get(session_id).state.hole_cards(0)
        ]
        assert state["private"][1:] == [[None, None]] * 3
        assert len(state["public"]) == (0, 3, 4, 5)[state["round_index"]]
        assert view["result"] is None
        legal = {action["kind"] for action in state["legal_actions"]}
        response = client.post(
            f"/api/session/{session_id}/action",
            json={"kind": "check" if "check" in legal else "call"},
        )
        assert response.status_code == 200
        view = response.json()
    assert streets == {0, 1, 2, 3}


def test_session_restores_across_store_instances(client: TestClient, tmp_path, monkeypatch):
    created = client.post(
        "/api/session",
        json={"agent_keys": ["bandit", "opponent_model", "random"], "seed": 15},
    ).json()
    session_id = created["session_id"]
    action = created["state"]["legal_actions"][0]["kind"]
    updated = client.post(f"/api/session/{session_id}/action", json={"kind": action}).json()
    before = api_module.store.get(session_id)
    learning = {seat: agent.persistence_state() for seat, agent in before.agents.items()}
    rng_state = before.rng.getstate()

    monkeypatch.setattr(api_module, "store", SessionStore(tmp_path / "sessions.sqlite3"))
    restored = api_module.store.get(session_id)
    assert client.get(f"/api/session/{session_id}").json() == updated
    assert restored.rng.getstate() == rng_state
    assert {seat: agent.persistence_state() for seat, agent in restored.agents.items()} == learning

    if updated["state"]["is_terminal"]:
        next_hand = client.post(f"/api/session/{session_id}/new-hand").json()
        assert next_hand["hands"] == updated["hands"]
        assert next_hand["score"] == updated["score"]
        monkeypatch.setattr(api_module, "store", SessionStore(tmp_path / "sessions.sqlite3"))
        assert client.get(f"/api/session/{session_id}").json() == next_hand


def test_failed_action_does_not_change_persisted_session(client: TestClient, tmp_path, monkeypatch):
    created = client.post("/api/session", json={"agent_key": "random", "seed": 1}).json()
    session_id = created["session_id"]
    legal = {action["kind"] for action in created["state"]["legal_actions"]}
    illegal = "fold" if "fold" not in legal else "check"
    assert client.post(f"/api/session/{session_id}/action", json={"kind": illegal}).status_code == 409
    monkeypatch.setattr(api_module, "store", SessionStore(tmp_path / "sessions.sqlite3"))
    assert client.get(f"/api/session/{session_id}").json() == created


def test_restored_game_continues_with_same_random_and_learning_state(client: TestClient, tmp_path):
    created = client.post(
        "/api/session",
        json={"agent_keys": ["bandit", "opponent_model", "random"], "seed": 15},
    ).json()
    session_id = created["session_id"]
    duplicate = tmp_path / "duplicate.sqlite3"
    shutil.copyfile(tmp_path / "sessions.sqlite3", duplicate)
    restored_store = SessionStore(duplicate)

    def play(session):
        legal = {action.kind.value for action in session.state.legal_actions()}
        session.human_action("check" if "check" in legal else "call")
        session.run_agent_turns()
        session.settle_if_over()

    original = api_module.store.update(session_id, play)
    restored = restored_store.update(session_id, play)
    assert restored.view() == original.view()
    assert restored.rng.getstate() == original.rng.getstate()
    assert [agent.persistence_state() for agent in restored.agents.values()] == [
        agent.persistence_state() for agent in original.agents.values()
    ]


def test_tuners_learn_and_resume_across_store_instances(client: TestClient, tmp_path):
    created = client.post(
        "/api/session",
        json={"agent_keys": ["tight_passive", "random", "heuristic"], "seed": 15},
    ).json()
    session_id = created["session_id"]

    def finish_hand(session):
        while not session.state.is_terminal:
            legal = {action.kind.value for action in session.state.legal_actions()}
            kind = "fold" if "fold" in legal else "check"
            session.human_action(kind)
            session.run_agent_turns()
        session.settle_if_over()
        session.settle_if_over()

    for hand in range(9):
        if hand:
            api_module.store.update(session_id, lambda session: session.start_hand())
        api_module.store.update(session_id, finish_hand)

    original = api_module.store.get(session_id)
    assert original.hands == 9
    for tuner in original.tuners.values():
        assert tuner.hands_observed == 9
        assert tuner.persistence_state()["applied"]
        assert len(tuner.persistence_state()["buffer"]) == 1

    duplicate = tmp_path / "duplicate.sqlite3"
    shutil.copyfile(tmp_path / "sessions.sqlite3", duplicate)
    restored_store = SessionStore(duplicate)
    restored = restored_store.get(session_id)
    assert {seat: tuner.persistence_state() for seat, tuner in restored.tuners.items()} == {
        seat: tuner.persistence_state() for seat, tuner in original.tuners.items()
    }
    assert restored.agents[1].profile == original.agents[1].profile
    assert restored.agents[2].bet_bias == original.agents[2].bet_bias

    def next_hand(session):
        session.start_hand()
        finish_hand(session)

    original = api_module.store.update(session_id, next_hand)
    restored = restored_store.update(session_id, next_hand)
    assert restored.view() == original.view()
    assert {seat: tuner.persistence_state() for seat, tuner in restored.tuners.items()} == {
        seat: tuner.persistence_state() for seat, tuner in original.tuners.items()
    }


@pytest.mark.parametrize(
    "agent_key",
    [
        "random", "heuristic", "tight_passive", "loose_aggressive", "opponent_model",
        "bandit", "contextual_bandit", "equity", "mcts", "ismcts",
        "supervised_tree",
    ],
)
def test_each_holdem_agent_resumes_behavior_across_sessions(
    tmp_path, monkeypatch, agent_key
):
    import poker.api.sessions as sessions
    from poker.agents.equity_agent import EquityAgent
    from poker.agents.ismcts import InformationSetMCTSAgent
    from poker.agents.mcts import MCTSAgent

    original_factory = sessions.create_agent

    def fast_factory(key, variant):
        agent = original_factory(key, variant)
        if isinstance(agent, (MCTSAgent, InformationSetMCTSAgent)):
            agent.iterations = 6
        elif isinstance(agent, EquityAgent):
            agent.samples = 8
        return agent

    monkeypatch.setattr(sessions, "create_agent", fast_factory)
    original_path = tmp_path / "original.sqlite3"
    original_store = SessionStore(original_path)
    session = original_store.create(
        "holdem", agent_keys=[agent_key, "random", "random"], seed=15
    )

    def finish_hand(current):
        while not current.state.is_terminal:
            legal = {action.kind.value for action in current.state.legal_actions()}
            current.human_action("fold" if "fold" in legal else "check")
            current.run_agent_turns()
        current.settle_if_over()

    def next_hand(current):
        current.start_hand()
        finish_hand(current)

    original_store.update(session.id, finish_hand)
    for _ in range(8):
        original_store.update(session.id, next_hand)
    before = original_store.get(session.id)
    assert before.hands == 9
    if 1 in before.tuners:
        assert before.tuners[1].hands_observed == 9
        assert len(before.tuners[1].persistence_state()["buffer"]) == 1
        assert before.tuners[1].persistence_state()["applied"]
    if agent_key == "opponent_model":
        learning = before.agents[1].learning_summary()
        assert learning
        assert all(key.startswith("seat:") for key in learning)
    if agent_key == "bandit":
        assert sum(
            arm["hands"] for arm in before.agents[1].learning_summary()["table"].values()
        ) > 0

    duplicate = tmp_path / "duplicate.sqlite3"
    shutil.copyfile(original_path, duplicate)
    restored_store = SessionStore(duplicate)
    original = before
    for _ in range(8):
        next_hand(original)
        restored = restored_store.update(session.id, next_hand)
        assert restored.view() == original.view()
        assert restored.rng.getstate() == original.rng.getstate()
        assert {
            seat: agent.persistence_state() for seat, agent in restored.agents.items()
        } == {
            seat: agent.persistence_state() for seat, agent in original.agents.items()
        }
        assert {
            seat: tuner.persistence_state() for seat, tuner in restored.tuners.items()
        } == {
            seat: tuner.persistence_state() for seat, tuner in original.tuners.items()
        }
    if 1 in original.tuners:
        assert original.tuners[1].hands_observed == 17


def test_bandit_selected_profile_survives_mid_hand_restore(tmp_path):
    store = SessionStore(tmp_path / "original.sqlite3")
    session = store.create(
        "holdem", agent_keys=["random", "bandit", "random"], seed=7
    )
    assert not session.state.is_terminal
    assert session.agents[2].persistence_state()["selected"] is not None
    duplicate = tmp_path / "duplicate.sqlite3"
    shutil.copyfile(tmp_path / "original.sqlite3", duplicate)
    restored_store = SessionStore(duplicate)
    assert restored_store.get(session.id).agents[2].persistence_state() == (
        session.agents[2].persistence_state()
    )

    def finish_hand(current):
        while not current.state.is_terminal:
            legal = {action.kind.value for action in current.state.legal_actions()}
            current.human_action("check" if "check" in legal else "call")
            current.run_agent_turns()
        current.settle_if_over()

    original = session
    finish_hand(original)
    restored = restored_store.update(session.id, finish_hand)
    assert restored.view() == original.view()
    assert restored.rng.getstate() == original.rng.getstate()
    assert restored.agents[2].persistence_state() == original.agents[2].persistence_state()
    assert restored.agents[2].persistence_state()["selected"] is None
    assert sum(
        arm["hands"] for arm in restored.agents[2].learning_summary()["table"].values()
    ) == 1


def test_legacy_session_without_tuners_remains_loadable(client: TestClient, tmp_path):
    created = client.post("/api/session", json={"agent_key": "random", "seed": 1}).json()
    with sqlite3.connect(tmp_path / "sessions.sqlite3") as connection:
        payload = connection.execute(
            "SELECT payload FROM sessions WHERE id = ?", (created["session_id"],)
        ).fetchone()[0]
        data = json.loads(payload)
        del data["tuners"]
        connection.execute(
            "UPDATE sessions SET payload = ? WHERE id = ?",
            (json.dumps(data), created["session_id"]),
        )
    restored = api_module.store.get(created["session_id"])
    assert restored.view() == created
    assert all(tuner.hands_observed == 0 for tuner in restored.tuners.values())


def test_unsupported_session_format_is_not_reported_as_missing(client: TestClient, tmp_path):
    created = client.post("/api/session", json={"seed": 1}).json()
    with sqlite3.connect(tmp_path / "sessions.sqlite3") as connection:
        connection.execute(
            "UPDATE sessions SET payload = ? WHERE id = ?",
            ('{"version": 999}', created["session_id"]),
        )
    with pytest.raises(ValueError, match="Unsupported session format"):
        client.get(f"/api/session/{created['session_id']}")


@pytest.mark.parametrize("agent_key", ["opponent_model", "bandit"])
def test_online_agents_learn_during_human_session(client: TestClient, agent_key: str):
    session = client.post(
        "/api/session",
        json={"variant": "holdem", "agent_key": agent_key, "human_seat": 0, "seed": 15},
    ).json()
    session_id = session["session_id"]
    view = session

    for _ in range(30):
        if view["state"]["is_terminal"]:
            break
        legal = {action["kind"] for action in view["state"]["legal_actions"]}
        kind = "check" if "check" in legal else "call"
        response = client.post(
            f"/api/session/{session_id}/action", json={"kind": kind}
        )
        assert response.status_code == 200
        view = response.json()

    agent = api_module.store.get(session_id).agent
    learning = agent.learning_summary()
    if agent_key == "opponent_model":
        assert learning
        assert all(key.startswith("seat:") for key in learning)
    else:
        assert "table" in learning


def test_unknown_session_returns_404(client: TestClient):
    assert client.get("/api/session/yok").status_code == 404


def test_illegal_action_returns_conflict(client: TestClient):
    session = client.post(
        "/api/session",
        json={"variant": "holdem", "agent_key": "random", "human_seat": 0, "seed": 1},
    ).json()
    # Sira insandayken yasal aksiyon disindaki bir hamle reddedilir.
    kind = "fold" if any(
        action["kind"] == "check" for action in session["state"]["legal_actions"]
    ) else "check"
    response = client.post(f"/api/session/{session['session_id']}/action", json={"kind": kind})
    assert response.status_code == 409


def test_playing_a_hand_reaches_terminal_state(client: TestClient):
    session = client.post(
        "/api/session",
        json={"variant": "holdem", "agent_key": "heuristic", "human_seat": 0, "seed": 2},
    ).json()
    session_id = session["session_id"]

    view = session
    for _ in range(30):
        if view["state"]["is_terminal"]:
            break
        legal = view["state"]["legal_actions"]
        response = client.post(
            f"/api/session/{session_id}/action", json={"kind": legal[0]["kind"]}
        )
        assert response.status_code == 200
        view = response.json()

    assert view["state"]["is_terminal"] is True
    assert view["result"] is not None
    assert view["hands"] == 1

    # Yeni el baslatildiginda el sayaci korunur, skor tasinir.
    new_hand = client.post(f"/api/session/{session_id}/new-hand").json()
    assert new_hand["hands"] == 1
    assert new_hand["state"]["is_terminal"] is False


def test_coach_returns_comparison_when_it_is_my_turn(client: TestClient):
    session = client.post(
        "/api/session",
        json={"variant": "holdem", "agent_key": "random", "human_seat": 0, "seed": 3},
    ).json()
    response = client.post(f"/api/session/{session['session_id']}/coach")
    assert response.status_code == 200
    body = response.json()
    assert 0.0 <= body["equity"] <= 1.0
    assert {a["key"] for a in body["approaches"]} == {
        "mcts",
        "heuristic",
        "equity",
    }
    assert body["advice"]


def test_benchmark_reports_measurements(client: TestClient):
    response = client.post(
        "/api/benchmark",
        json={
            "variant": "holdem",
            "agent_a": "heuristic",
            "agent_b": "random",
            "hands": 40,
            "seed": 11,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["hands"] == 40
    assert "ci95_per_hand" in body["player_a"]
    assert body["player_a"]["wins"] + body["player_a"]["losses"] + body["player_a"]["pushes"] == 40
    sample = body["samples"][0]
    assert len(sample["returns"]) == 4
    assert sum(sample["returns"]) == pytest.approx(0.0)


def test_benchmark_rejects_unknown_agent(client: TestClient):
    response = client.post(
        "/api/benchmark",
        json={"variant": "holdem", "agent_a": "yok", "agent_b": "random", "hands": 10},
    )
    assert response.status_code == 400


@pytest.mark.parametrize("endpoint", ["/api/session", "/api/benchmark", "/api/simulation"])
@pytest.mark.parametrize("variant", ["kuhn", "leduc"])
def test_non_holdem_variants_are_rejected(client: TestClient, endpoint: str, variant: str):
    response = client.post(endpoint, json={"variant": variant})
    assert response.status_code == 422
    assert any(error["loc"] == ["body", "variant"] for error in response.json()["detail"])


def test_removed_exploitability_endpoint_is_not_available(client: TestClient):
    assert client.post("/api/exploitability", json={"variant": "kuhn"}).status_code == 404


def test_default_session_and_benchmark_use_holdem(client: TestClient):
    session = client.post("/api/session", json={"seed": 10})
    assert session.status_code == 200
    assert session.json()["variant"] == "holdem"
    benchmark = client.post("/api/benchmark", json={"hands": 2})
    assert benchmark.status_code == 200
    assert benchmark.json()["variant"] == "holdem"


def test_index_page_is_served(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert '<html lang="en">' in response.text
    assert "Poker Training Table" in response.text
    assert "Texas Hold'em" in response.text
    assert 'id="variant"' not in response.text


def test_static_assets_are_served(client: TestClient):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200

# --- simulasyon ucu ------------------------------------------------------
def test_simulation_endpoint_returns_leaderboard(client: TestClient):
    response = client.post(
        "/api/simulation",
        json={
            "variant": "holdem",
            "agents": ["heuristic", "equity", "random", "mcts"],
            "hands_per_table": 6,
            "seed": 5,
        },
    )
    assert response.status_code == 200
    body = response.json()

    assert body["mode"] == "adaptive"
    assert len(body["leaderboard"]) == 4
    assert len(body["tables"]) == 1
    assert body["total_hands"] == 6
    assert len(body["tables"][0]["seats"]) == 4
    assert sum(body["tables"][0]["button_hands_per_seat"]) == 6
    assert body["zero_sum_check"] == pytest.approx(0.0)
    assert [row["rank"] for row in body["leaderboard"]] == [1, 2, 3, 4]


def test_simulation_endpoint_adaptive_records_traces(client: TestClient):
    body = client.post(
        "/api/simulation",
        json={
            "variant": "holdem",
            "agents": ["heuristic", "equity", "random", "mcts"],
            "hands_per_table": 16,
            "mode": "adaptive",
            "seed": 3,
            "adapt_window": 4,
        },
    ).json()

    assert body["mode"] == "adaptive"
    assert any(row["adaptations"] for row in body["leaderboard"])
    for row in body["leaderboard"]:
        assert row["adaptive"] is True


def test_simulation_endpoint_rejects_unknown_agent(client: TestClient):
    response = client.post(
        "/api/simulation",
        json={"variant": "holdem", "agents": ["random", "hayalet", "random", "random"], "hands_per_table": 4},
    )
    assert response.status_code == 400


def test_simulation_endpoint_validates_agent_count(client: TestClient):
    response = client.post(
        "/api/simulation",
        json={"variant": "holdem", "agents": ["random", "random", "random"], "hands_per_table": 4},
    )
    assert response.status_code == 422  # pydantic min_length


def test_simulation_rejects_removed_fixed_mode(client: TestClient):
    response = client.post("/api/simulation", json={"mode": "fixed"})
    assert response.status_code == 422


def test_health_exposes_modes(client: TestClient):
    body = client.get("/api/health").json()
    assert set(body["modes"]) == {"adaptive"}
