"""FastAPI web katmani.

Uclar:
    GET  /api/config              -> varyantlar ve ajan katalogu
    POST /api/session             -> yeni oturum (insan + AI)
    GET  /api/session/{id}        -> oturum gorunumu
    POST /api/session/{id}/action -> insan aksiyonu (ardindan AI oynar)
    POST /api/session/{id}/coach  -> karsilastirmali kocluk
    POST /api/session/{id}/new-hand
    POST /api/benchmark           -> ajan karsilastirma kosusu + olcumler
    POST /api/simulation          -> 4 ajanli round-robin lig (sabit/adaptif)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from poker.agents import AGENT_METADATA, agent_metadata, create_agent
from poker.agents.cfr import CFRAgent, EpsilonNashAgent
from poker.api.sessions import SessionStore
from poker.core.engine import IllegalActionError
from poker.core.games import GAMES, get_game
from poker.match.metrics import profile_exploitability, profile_value
from poker.match.runner import IllegalAgentAction, play_match
from poker.match.simulation import MODES, run_simulation

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Poker Egitim Uygulamasi", version="0.1.0")
store = SessionStore()


@app.middleware("http")
async def no_store_static(request, call_next):
    """Gelistirme kolayligi: statik dosyalar tarayicida onbellege alinmasin.

    Arayuz uzerinde calisirken eski JS/CSS'in takili kalmasi ogrenmeyi
    zorlastirdigi icin bu uygulamada bilincli olarak onbellek kapatilir.
    """
    response = await call_next(request)
    if request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


# -- istek modelleri ----------------------------------------------------
class SessionRequest(BaseModel):
    variant: Literal["kuhn", "leduc", "holdem"] = "holdem"
    agent_key: str = "cfr"
    human_seat: int = Field(default=0, ge=0, le=1)
    seed: int | None = None


class ActionRequest(BaseModel):
    kind: Literal["fold", "check", "call", "bet", "raise"]


class BenchmarkRequest(BaseModel):
    variant: Literal["kuhn", "leduc", "holdem"] = "leduc"
    agent_a: str = "cfr"
    agent_b: str = "random"
    hands: int = Field(default=200, ge=2, le=1000)
    seed: int = 42


class ExploitabilityRequest(BaseModel):
    variant: Literal["kuhn", "leduc"] = "kuhn"
    epsilon: float = Field(default=0.05, ge=0.0, le=1.0)
    iterations: int = Field(default=1000, ge=100, le=10000)


class SimulationRequest(BaseModel):
    """Cok ajanli simulasyon istegi.

    ``agents`` listesi 2..6 ajan alir; varsayilan 4 ajanlik lig.
    Ayni ajan anahtari birden fazla kez verilebilir (ozdes ajanlar yarisir).
    """

    variant: Literal["kuhn", "leduc", "holdem"] = "holdem"
    agents: list[str] = Field(
        default_factory=lambda: ["heuristic", "equity", "random", "mcts"],
        min_length=2,
        max_length=6,
    )
    hands_per_pair: int = Field(default=30, ge=2, le=200)
    mode: Literal["fixed", "adaptive"] = "fixed"
    seed: int = 42
    fast: bool = True
    adapt_window: int = Field(default=8, ge=2, le=50)


# -- uclar --------------------------------------------------------------
@app.get("/api/config")
def config() -> dict:
    return {
        "variants": [
            {
                "key": key,
                "rules": {
                    "ante": game.rules.ante,
                    "blinds": list(game.rules.blinds) if game.rules.blinds else None,
                    "bet_sizes": list(game.rules.bet_sizes),
                    "max_raises_per_round": game.rules.max_raises_per_round,
                    "public_cards": game.rules.public_cards,
                    "round_names": list(game.rules.round_names or ()),
                    "num_deals": len(game.enumerate_deals()) if game.enumerable else None,
                },
                "agents": [agent["key"] for agent in agent_metadata(key)],
                "description": game.rules.description,
            }
            for key, game in GAMES.items()
        ],
        "agents": AGENT_METADATA,
    }


@app.post("/api/session")
def create_session(request: SessionRequest) -> dict:
    try:
        session = store.create(
            variant=request.variant,
            agent_key=request.agent_key,
            human_seat=request.human_seat,
            seed=request.seed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    view = session.view()
    session.settle_if_over()
    view["score"] = list(session.score)
    view["hands"] = session.hands
    return view


@app.get("/api/session/{session_id}")
def get_session(session_id: str) -> dict:
    try:
        session = store.get(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session.view()


@app.post("/api/session/{session_id}/action")
def act(session_id: str, request: ActionRequest) -> dict:
    try:
        session = store.get(session_id)
        session.human_action(request.kind)
        session.run_agent_turns()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (IllegalActionError, IllegalAgentAction) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.settle_if_over()
    return session.view()


@app.post("/api/session/{session_id}/new-hand")
def new_hand(session_id: str) -> dict:
    try:
        session = store.get(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    session.settle_if_over()
    session.start_hand()
    session.settle_if_over()
    return session.view()


@app.post("/api/session/{session_id}/coach")
def coach(session_id: str) -> dict:
    try:
        session = store.get(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if session.state.is_terminal:
        raise HTTPException(status_code=409, detail="el bitti; kocluk icin yeni el baslatin")
    if session.state.current_player() != session.human_seat:
        raise HTTPException(status_code=409, detail="kocluk yalnizca sizin siranizda alinabilir")
    return session.coach.compare(session.state, session.human_seat).as_dict()


@app.post("/api/benchmark")
def benchmark(request: BenchmarkRequest) -> dict:
    try:
        game = get_game(request.variant)
        agent_a = create_agent(request.agent_a, game.rules.name)
        agent_b = create_agent(request.agent_b, game.rules.name)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    report = play_match(game, agent_a, agent_b, hands=request.hands, seed=request.seed)
    return report.as_dict(include_samples=True)


@app.post("/api/exploitability")
def exploitability(request: ExploitabilityRequest) -> dict:
    game = get_game(request.variant)
    cfr = CFRAgent(iterations=request.iterations, game=game)
    cfr.train()
    agent = EpsilonNashAgent(cfr=cfr, epsilon=request.epsilon)
    value, _ = profile_value(game, agent.policy)
    nash_conv = profile_exploitability(game, agent.policy)
    return {
        "variant": request.variant,
        "epsilon": request.epsilon,
        "iterations": request.iterations,
        "player_0_value": round(value, 6),
        "nash_conv": round(nash_conv, 6),
    }


@app.post("/api/simulation")
def simulation(request: SimulationRequest) -> dict:
    """Cok ajanli round-robin lig kosusu (sabit ya da adaptif strateji)."""
    try:
        report = run_simulation(
            variant=request.variant,
            agent_keys=list(request.agents),
            hands_per_pair=request.hands_per_pair,
            mode=request.mode,
            seed=request.seed,
            fast=request.fast,
            adapt_window=request.adapt_window,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return report.as_dict()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "sessions": len(store), "modes": list(MODES)}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
