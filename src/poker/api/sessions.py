"""Oyun oturumlari: insan oyuncu + AI rakip.

Durum bellekte tutulur (egitim uygulamasi icin yeterli). Her oturum kendi
rastgelelik kaynagini (rng) ve skor tablosunu tasir; boylece testlerde
tekrarlanabilir davranis elde edilir.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field

from poker.agents import create_agent
from poker.agents.base import BaseAgent
from poker.core.actions import Action
from poker.core.engine import LimitPoker, LimitPokerState, IllegalActionError
from poker.core.games import get_game
from poker.explain.coach import Coach

MAX_EVENTS = 200


def resolve_action(state: LimitPokerState, kind: str) -> Action:
    """Aksiyon tipine (fold/check/call/bet/raise) karsilik gelen yasal aksiyonu bulur.

    Limit pokerde her tipten en fazla bir yasal aksiyon vardir; bu yuzden
    istemci fis miktari gondermek zorunda kalmaz (hatali miktar riski kalkar).
    """
    for action in state.legal_actions():
        if action.kind.value == kind:
            return action
    legal = [a.kind.value for a in state.legal_actions()]
    raise IllegalActionError(f"'{kind}' su anda yasal degil. Yasal tipler: {legal}")


@dataclass
class Session:
    id: str
    game: LimitPoker
    agent_key: str
    agent: BaseAgent
    human_seat: int
    rng: random.Random
    coach: Coach = field(default_factory=Coach)
    state: LimitPokerState = field(init=False)
    score: list[float] = field(default_factory=lambda: [0.0, 0.0])
    hands: int = 0
    events: list[dict] = field(default_factory=list)
    _settled: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.state = self.new_state()

    def new_state(self) -> LimitPokerState:
        return self.game.initial_state(self.rng)

    @property
    def opponent_seat(self) -> int:
        return 1 - self.human_seat

    def add_event(self, event: dict) -> None:
        self.events.append(event)
        if len(self.events) > MAX_EVENTS:
            del self.events[: MAX_EVENTS // 2]

    # -- akis -----------------------------------------------------------
    def human_action(self, kind: str) -> None:
        if self.state.is_terminal:
            raise IllegalActionError("el bitti; yeni el baslatin")
        if self.state.current_player() != self.human_seat:
            raise IllegalActionError("sira sizde degil")
        action = resolve_action(self.state, kind)
        self._apply(action, actor="human", seat=self.human_seat)

    def _apply(self, action: Action, actor: str, seat: int) -> None:
        agent = self.agent if seat == self.opponent_seat else None
        explanation = ""
        if agent is not None:
            explanation = self.coach.explain_action(self.state, seat, agent, action)
        else:
            self.agent.observe_opponent_action(action, "human")
        self.state = self.state.apply(action)
        self.add_event(
            {
                "actor": actor,
                "seat": seat,
                "agent": agent.key if agent else "human",
                "action": action.kind.value,
                "label": action.label_tr,
                "explanation": explanation,
            }
        )

    def run_agent_turns(self) -> None:
        """El bitene kadar ya da sira insana gelene kadar AI oynatir."""
        while not self.state.is_terminal and self.state.current_player() != self.human_seat:
            seat = self.state.current_player()
            action = self.agent.act(self.state, seat, self.rng)
            if action not in self.state.legal_actions():  # pragma: no cover - savunma
                raise IllegalActionError(f"{self.agent.key} yasal olmayan aksiyon uretti")
            self._apply(action, actor="agent", seat=seat)

    def result_for(self, state: LimitPokerState | None = None) -> dict | None:
        """El bittiyse sonuc ozeti dondurur; yan etkisi yoktur."""
        current = state if state is not None else self.state
        if not current.is_terminal:
            return None
        returns = current.returns()
        folded = current.progress.folded is not None
        winner = (1 - current.progress.folded) if folded else current.showdown_winner()
        return {
            "returns": list(returns),
            "human_return": returns[self.human_seat],
            "showdown": not folded,
            "winner": winner,
            "summary": self._hand_summary(returns),
            "reveal": {
                "players": [
                    [{"label": c.label, "suit": c.suit.value} for c in current.hole_cards(seat)]
                    for seat in (0, 1)
                ],
                "public": [
                    {"label": c.label, "suit": c.suit.value} for c in current.deal.public
                ],
            },
        }

    def settle_if_over(self) -> dict | None:
        """El bittiyse skoru bir kez gunceller ve sonucu dondurur."""
        result = self.result_for()
        if result is None or self._settled:
            return result
        returns = self.state.returns()
        for seat in (0, 1):
            self.score[seat] += returns[seat]
        self.agent.observe_result(returns[self.opponent_seat])
        self.hands += 1
        self._settled = True
        self.add_event(
            {
                "actor": "system",
                "seat": None,
                "agent": "system",
                "action": "hand_over",
                "label": result["summary"],
                "explanation": "",
            }
        )
        return result

    def _hand_summary(self, returns: tuple[float, float]) -> str:
        mine = returns[self.human_seat]
        if mine > 0:
            return f"Eli kazandin: {mine:+.0f} fiş."
        if mine < 0:
            return f"Eli kaybettin: {mine:+.0f} fiş."
        return "Berabere: 0 fiş."

    def start_hand(self) -> None:
        self.agent.set_opponent("human")
        self.state = self.new_state()
        self.events.clear()
        self._settled = False
        self.run_agent_turns()

    def view(self) -> dict:
        return {
            "session_id": self.id,
            "variant": self.game.rules.name,
            "variant_description": self.game.rules.description,
            "human_seat": self.human_seat,
            "opponent": {"key": self.agent.key, "label": self.agent.label_tr},
            "state": self.state.describe(viewer=self.human_seat),
            "score": list(self.score),
            "hands": self.hands,
            "events": list(self.events),
            "result": self.result_for(),
        }


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(
        self,
        variant: str,
        agent_key: str,
        human_seat: int = 0,
        seed: int | None = None,
    ) -> Session:
        if human_seat not in (0, 1):
            raise ValueError("human_seat 0 veya 1 olmali")
        game = get_game(variant)
        agent = create_agent(agent_key, game.rules.name)
        session = Session(
            id=uuid.uuid4().hex[:12],
            game=game,
            agent_key=agent_key,
            agent=agent,
            human_seat=human_seat,
            rng=random.Random(seed),
        )
        session.start_hand()
        self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Session:
        try:
            return self._sessions[session_id]
        except KeyError as exc:
            raise KeyError(f"oturum bulunamadi: {session_id}") from exc

    def drop(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def __len__(self) -> int:
        return len(self._sessions)
