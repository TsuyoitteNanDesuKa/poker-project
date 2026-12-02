"""FastAPI web katmani.

Uclar:
    GET  /api/config              -> varyantlar ve ajan katalogu
    POST /api/session             -> yeni oturum (insan + AI)
    GET  /api/session/{id}        -> oturum gorunumu
    POST /api/session/{id}/action -> insan aksiyonu (ardindan AI oynar)
    POST /api/session/{id}/coach  -> karsilastirmali kocluk
    POST /api/session/{id}/new-hand
    POST /api/benchmark           -> ajan karsilastirma kosusu + olcumler
    POST /api/simulation          -> dort oyunculu masa (sabit/adaptif)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from poker.agents import agent_metadata, create_agent
from poker.api.sessions import SessionNotFound, SessionStore
from poker.core.engine import IllegalActionError
from poker.core.games import HOLDEM, get_game
from poker.match.runner import IllegalAgentAction, play_match
from poker.match.simulation import MODES, run_simulation

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Poker Training App", version="0.1.0")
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
    variant: Literal["holdem"] = "holdem"
    agent_key: str = "equity"
    agent_keys: list[str] | None = Field(default=None, min_length=3, max_length=3)
    human_seat: int = Field(default=0, ge=0, le=3)
    seed: int | None = None


class ActionRequest(BaseModel):
    kind: Literal["fold", "check", "call", "bet", "raise"]


class BenchmarkRequest(BaseModel):
    variant: Literal["holdem"] = "holdem"
    agent_a: str = "equity"
    agent_b: str = "random"
    hands: int = Field(default=200, ge=2, le=1000)
    seed: int = 42


class SimulationRequest(BaseModel):
    """Cok ajanli simulasyon istegi.

    ``agents`` listesi 2..6 ajan alir; varsayilan 4 ajanlik lig.
    Ayni ajan anahtari birden fazla kez verilebilir (ozdes ajanlar yarisir).
    """

    variant: Literal["holdem"] = "holdem"
    agents: list[str] = Field(
        default_factory=lambda: ["heuristic", "equity", "random", "mcts"],
        min_length=4,
        max_length=4,
    )
    hands_per_table: int = Field(default=30, ge=2, le=200)
    mode: Literal["fixed", "adaptive"] = "fixed"
    seed: int = 42
    fast: bool = True
    adapt_window: int = Field(default=8, ge=2, le=50)


# -- uclar --------------------------------------------------------------
@app.get("/api/config")
def config() -> dict:
    game = HOLDEM
    agents = agent_metadata("holdem")
    return {
        "variants": [
            {
                "key": "holdem",
                "rules": {
                    "ante": game.rules.ante,
                    "blinds": list(game.rules.blinds) if game.rules.blinds else None,
                    "bet_sizes": list(game.rules.bet_sizes),
                    "max_raises_per_round": game.rules.max_raises_per_round,
                    "public_cards": game.rules.public_cards,
                    "round_names": list(game.rules.round_names or ()),
                    "num_players": game.num_players,
                    "num_deals": len(game.enumerate_deals()) if game.enumerable else None,
                },
                "agents": [agent["key"] for agent in agents],
                "description": game.rules.description,
            }
        ],
        "agents": agents,
    }


@app.post("/api/session")
def create_session(request: SessionRequest) -> dict:
    try:
        session = store.create(
            variant=request.variant,
            agent_key=request.agent_key,
            agent_keys=request.agent_keys,
            human_seat=request.human_seat,
            seed=request.seed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return session.view()


@app.get("/api/session/{session_id}")
def get_session(session_id: str) -> dict:
    try:
        session = store.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session.view()


@app.post("/api/session/{session_id}/action")
def act(session_id: str, request: ActionRequest) -> dict:
    def apply_action(session):
        session.human_action(request.kind)
        session.run_agent_turns()
        session.settle_if_over()

    try:
        session = store.update(session_id, apply_action)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (IllegalActionError, IllegalAgentAction) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return session.view()


@app.post("/api/session/{session_id}/new-hand")
def new_hand(session_id: str) -> dict:
    def start_next_hand(session):
        session.settle_if_over()
        session.start_hand()
        session.settle_if_over()

    try:
        session = store.update(session_id, start_next_hand)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return session.view()


@app.post("/api/session/{session_id}/coach")
def coach(session_id: str) -> dict:
    try:
        session = store.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if session.state.is_terminal:
        raise HTTPException(status_code=409, detail="The hand is over; start a new hand to request coaching.")
    if session.state.current_player() != session.human_seat:
        raise HTTPException(status_code=409, detail="You can only request coaching on your turn.")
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


@app.post("/api/simulation")
def simulation(request: SimulationRequest) -> dict:
    """Dort ajanli masa simulasyonu (sabit ya da adaptif strateji)."""
    try:
        report = run_simulation(
            variant=request.variant,
            agent_keys=list(request.agents),
            hands_per_pair=request.hands_per_table,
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
