"""Web katmani testleri (sozlesme / API testleri)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from poker.api.app import app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_config_lists_variants_and_agents(client: TestClient):
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.json()
    assert {v["key"] for v in body["variants"]} == {"kuhn", "leduc", "holdem"}
    assert {a["key"] for a in body["agents"]} >= {
        "random",
        "heuristic",
        "minimax",
        "mcts",
        "cfr",
        "equity",
    }

    variants = {v["key"]: v for v in body["variants"]}
    assert variants["holdem"]["rules"]["num_deals"] is None  # numaralandirilamaz
    assert "cfr" not in variants["holdem"]["agents"]


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_session_can_be_created_and_viewed(client: TestClient):
    created = client.post(
        "/api/session",
        json={"variant": "kuhn", "agent_key": "heuristic", "human_seat": 0, "seed": 5},
    )
    assert created.status_code == 200
    session = created.json()
    assert session["variant"] == "kuhn"
    assert session["human_seat"] == 0
    assert session["state"]["current_player"] == 0  # insan ilk oynar

    fetched = client.get(f"/api/session/{session['session_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["session_id"] == session["session_id"]


def test_unknown_session_returns_404(client: TestClient):
    assert client.get("/api/session/yok").status_code == 404


def test_illegal_action_returns_conflict(client: TestClient):
    session = client.post(
        "/api/session",
        json={"variant": "kuhn", "agent_key": "random", "human_seat": 0, "seed": 1},
    ).json()
    # Ilk sirada bahis yok; "call" yasal degil.
    response = client.post(
        f"/api/session/{session['session_id']}/action", json={"kind": "call"}
    )
    assert response.status_code == 409


def test_playing_a_hand_reaches_terminal_state(client: TestClient):
    session = client.post(
        "/api/session",
        json={"variant": "kuhn", "agent_key": "heuristic", "human_seat": 0, "seed": 2},
    ).json()
    session_id = session["session_id"]

    view = session
    for _ in range(4):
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
        json={"variant": "kuhn", "agent_key": "random", "human_seat": 0, "seed": 3},
    ).json()
    response = client.post(f"/api/session/{session['session_id']}/coach")
    assert response.status_code == 200
    body = response.json()
    assert 0.0 <= body["equity"] <= 1.0
    assert {a["key"] for a in body["approaches"]} == {
        "cfr",
        "mcts",
        "heuristic",
        "minimax",
        "equity",
    }
    assert body["advice"]


def test_benchmark_reports_measurements(client: TestClient):
    response = client.post(
        "/api/benchmark",
        json={
            "variant": "kuhn",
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
    assert body["player_a"]["net"] + body["player_b"]["net"] == pytest.approx(0.0)


def test_benchmark_rejects_unknown_agent(client: TestClient):
    response = client.post(
        "/api/benchmark",
        json={"variant": "kuhn", "agent_a": "yok", "agent_b": "random", "hands": 10},
    )
    assert response.status_code == 400


def test_index_page_is_served(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert "Poker Egitim Masasi" in response.text


def test_static_assets_are_served(client: TestClient):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200
