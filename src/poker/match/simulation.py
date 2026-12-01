"""Sabit veya adaptif modda cok ajanli simulasyon.

Hold'em'de dort ajan ayni masada oynar; button her elde rotasyonla pozisyon
avantajini dengeler. Kuhn/Leduc gibi iki oyunculu arastirma oyunlari round-robin
eslesmelerini korur.

Sabit vs adaptif
----------------
Iki mod da **ayni baslangic parametreleriyle** yola cikar. Adaptif mod tuner
parametrelerini ve online ogrenme ajanlarini etkinlestirir; sabit mod tuner'i
calistirmaz, Bandit'i dengeli profilde tutar ve rakip modelinin gozlemlerini
kapatarak adil bir A/B karsilastirmasi saglar.
"""

from __future__ import annotations

import itertools
import random
import time
from dataclasses import dataclass, field

from poker.agents import create_agent
from poker.agents.base import BaseAgent
from poker.agents.tuning import Adaptation, Tuner, bind_tuner
from poker.core.engine import LimitPoker
from poker.core.games import get_game
from poker.match.metrics import confidence_interval_95
from poker.match.runner import play_hand

MODES = ("fixed", "adaptive")


@dataclass
class SimParticipant:
    """Simulasyona katilan tek bir ajan ve kumülatif kayitlari.

    ``tuner`` her iki modda da baglanir; ``adaptive`` yalnizca observe cagrilip
    cagrilmayacagini belirler. Boylece ``tunable`` ajanin **yeteneğini**
    tanimlar, modu degil.
    """

    index: int
    key: str
    label: str
    agent: BaseAgent
    tuner: Tuner | None
    adaptive: bool = False
    params_initial: dict[str, float] = field(default_factory=dict)
    hands: int = 0
    net: float = 0.0
    wins: int = 0
    losses: int = 0
    pushes: int = 0
    ev_series: list[float] = field(default_factory=list)
    adaptations: list[Adaptation] = field(default_factory=list)
    last_reason: str = ""

    @property
    def id(self) -> str:
        return f"{self.key}-{self.index + 1}"

    @property
    def tunable(self) -> bool:
        return self.tuner is not None or (
            self.adaptive and self.agent.learns_online
        )

    @property
    def ev_per_hand(self) -> float:
        return self.net / self.hands if self.hands else 0.0

    def record(self, value: float) -> None:
        self.hands += 1
        self.net += value
        self.ev_series.append(value)
        if value > 0:
            self.wins += 1
        elif value < 0:
            self.losses += 1
        else:
            self.pushes += 1

    def as_dict(self, rank: int) -> dict:
        low, high = confidence_interval_95(self.ev_series)
        return {
            "rank": rank,
            "id": self.id,
            "key": self.key,
            "label": self.label,
            "hands": self.hands,
            "net": round(self.net, 2),
            "ev_per_hand": round(self.ev_per_hand, 4),
            "ci95_per_hand": [round(low, 4), round(high, 4)],
            "wins": self.wins,
            "losses": self.losses,
            "pushes": self.pushes,
            "tunable": self.tunable,
            "adaptive": self.adaptive,
            "params_initial": {
                name: round(value, 3) for name, value in self.params_initial.items()
            },
            "params": (
                {name: round(value, 3) for name, value in self.tuner.snapshot().items()}
                if self.tuner
                else {}
            ),
            "adaptations": [change.as_dict() for change in self.adaptations],
            "learning": self.agent.learning_summary(),
        }


@dataclass
class PairingResult:
    """Iki ajan arasindaki eslesmenin ozeti (denetim/izleme icin)."""

    a: str
    b: str
    hands: int
    net_a: float
    net_b: float

    def as_dict(self) -> dict:
        return {
            "a": self.a,
            "b": self.b,
            "hands": self.hands,
            "net_a": round(self.net_a, 2),
            "net_b": round(self.net_b, 2),
        }


@dataclass
class TableResult:
    """Dort oyunculu masanin toplu ozeti."""

    seats: tuple[str, ...]
    hands: int
    net: tuple[float, ...]
    button_hands: tuple[int, ...]

    def as_dict(self) -> dict:
        return {
            "seats": list(self.seats),
            "hands": self.hands,
            "net": [round(value, 2) for value in self.net],
            "button_hands_per_seat": list(self.button_hands),
        }


@dataclass
class SimulationReport:
    variant: str
    mode: str
    hands_per_pair: int
    seed: int
    participants: list[SimParticipant]
    pairings: list[PairingResult]
    tables: list[TableResult] = field(default_factory=list)
    elapsed_ms: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def total_hands(self) -> int:
        if self.tables:
            return sum(table.hands for table in self.tables)
        return sum(pairing.hands for pairing in self.pairings)

    def leaderboard(self) -> list[SimParticipant]:
        return sorted(
            self.participants,
            key=lambda p: (p.ev_per_hand, p.net),
            reverse=True,
        )

    def as_dict(self) -> dict:
        ranked = self.leaderboard()
        return {
            "variant": self.variant,
            "mode": self.mode,
            "hands_per_pair": self.hands_per_pair,
            "hands_per_table": self.hands_per_pair if self.tables else None,
            "total_hands": self.total_hands,
            "seed": self.seed,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "leaderboard": [p.as_dict(rank) for rank, p in enumerate(ranked, start=1)],
            "pairings": [pairing.as_dict() for pairing in self.pairings],
            "tables": [table.as_dict() for table in self.tables],
            "notes": list(self.notes),
            "zero_sum_check": round(sum(p.net for p in self.participants), 6),
        }


# ---------------------------------------------------------------------
# Hazirlik
# ---------------------------------------------------------------------
def _prepare_agent(key: str, variant: str, adaptive: bool, fast: bool) -> SimParticipant:
    """Ajani kurar, simulasyon butcesini ayarlar ve (gerekirse) tuner baglar.

    ``fast`` acikken pahali ajanlarin butceleri kucultulur; boylece cok elli
    simulasyonlar makul surede tamamlanir. Bu ayar her iki modda da aynidir,
    dolayisiyla karsilastirma adil kalir.
    """
    agent = create_agent(key, variant)
    agent.set_adaptive(adaptive)

    if fast:
        from poker.agents.equity_agent import EquityAgent
        from poker.agents.ismcts import InformationSetMCTSAgent
        from poker.agents.mcts import MCTSAgent

        if isinstance(agent, EquityAgent):
            agent.samples = min(agent.samples, 60)
        elif isinstance(agent, MCTSAgent):
            agent.iterations = min(agent.iterations, 120)
        elif isinstance(agent, InformationSetMCTSAgent):
            agent.iterations = min(agent.iterations, 120)

    # Tuner her iki modda da baglanir: baslangic parametreleri ayni olsun.
    # Sabit modda ``observe`` hic cagrilmaz, yani parametreler degismez.
    tuner = bind_tuner(agent)
    return SimParticipant(
        index=-1,
        key=key,
        label=agent.label_tr,
        agent=agent,
        tuner=tuner,
        adaptive=adaptive,
        params_initial=tuner.snapshot() if tuner else {},
    )


def run_simulation(
    variant: str,
    agent_keys: list[str],
    hands_per_pair: int = 40,
    mode: str = "fixed",
    seed: int = 42,
    fast: bool = True,
    adapt_window: int = 8,
) -> SimulationReport:
    """Hold'em'de dort ajani tek masada; kucuk oyunlarda round-robin ligde oynatir.

    Parametreler
    ------------
    variant : "kuhn" | "leduc" | "holdem"
    agent_keys : ajan anahtarlari (Hold'em'de tam dort ajan)
    hands_per_pair : kucuk oyunlarda eslesme basina, Hold'em'de masa basina el
    mode : "fixed" (sabit strateji) | "adaptive" (kendini guncelleyen)
    seed : tekrarlanabilirlik tohumu
    fast : pahali ajanlarin butcelerini kucult (varsayilan acik)
    adapt_window : adaptif modda kac elde bir guncelleme yapilacagi
    """
    if mode not in MODES:
        raise ValueError(f"Unknown mode '{mode}'. Valid modes: {MODES}")
    game: LimitPoker = get_game(variant)
    if game.num_players == 4 and len(agent_keys) != 4:
        raise ValueError(f"Exactly four agents are required for {variant}.")
    if game.num_players == 2 and not 2 <= len(agent_keys) <= 6:
        raise ValueError("Two-player research games require between 2 and 6 agents.")
    if hands_per_pair < 1:
        raise ValueError("hands_per_pair must be positive.")
    if len(set(agent_keys)) == 1 and len(agent_keys) > 1:
        pass  # ayni tip ajanlar yarisabilir; engellemiyoruz

    adaptive = mode == "adaptive"
    rng = random.Random(seed)

    participants = [
        _prepare_agent(key, variant, adaptive, fast) for key in agent_keys
    ]
    for position, participant in enumerate(participants):
        participant.index = position

    # Adaptif penceresi simulasyon boyutuna gore ayarlanir.
    if adaptive:
        for participant in participants:
            if participant.tuner is not None:
                participant.tuner.window = max(2, min(adapt_window, hands_per_pair))

    pairings: list[PairingResult] = []
    tables: list[TableResult] = []
    started = time.perf_counter()

    if game.num_players == 4:
        tables.append(
            _play_table(game, participants, hands_per_pair, rng)
        )
    else:
        for first, second in itertools.combinations(range(len(participants)), 2):
            pairing = _play_pairing(
                game=game,
                participants=participants,
                first=first,
                second=second,
                hands=hands_per_pair,
                rng=rng,
            )
            pairings.append(pairing)

    elapsed = (time.perf_counter() - started) * 1000

    notes = _build_notes(participants, mode, variant)
    return SimulationReport(
        variant=variant,
        mode=mode,
        hands_per_pair=hands_per_pair,
        seed=seed,
        participants=participants,
        pairings=pairings,
        tables=tables,
        elapsed_ms=elapsed,
        notes=notes,
    )


def _play_table(
    game: LimitPoker,
    participants: list[SimParticipant],
    hands: int,
    rng: random.Random,
) -> TableResult:
    if len(participants) != game.num_players:
        raise ValueError(f"The table must have exactly {game.num_players} agents.")
    net = [0.0] * game.num_players
    agents = tuple(participant.agent for participant in participants)

    for hand_index in range(hands):
        _, record = play_hand(game, agents, rng, button=hand_index % game.num_players)
        for seat, participant in enumerate(participants):
            value = record.returns[seat]
            participant.record(value)
            net[seat] += value
            if participant.adaptive and participant.tuner is not None:
                changes = participant.tuner.observe(value)
                if changes:
                    participant.adaptations.extend(changes)
                    participant.last_reason = changes[-1].reason

    return TableResult(
        seats=tuple(participant.id for participant in participants),
        hands=hands,
        net=tuple(net),
        button_hands=tuple(
            sum(hand_index % game.num_players == seat for hand_index in range(hands))
            for seat in range(game.num_players)
        ),
    )


def _play_pairing(
    game: LimitPoker,
    participants: list[SimParticipant],
    first: int,
    second: int,
    hands: int,
    rng: random.Random,
) -> PairingResult:
    """Iki ajan arasinda ``hands`` el oynatir; koltuklar el bazinda degisir."""
    a = participants[first]
    b = participants[second]
    net_a = 0.0
    net_b = 0.0

    for hand_index in range(hands):
        # Tek el: kim 0. koltukta oturacak? Her elde degistir.
        swap = hand_index % 2 == 1
        seat_agents = (b.agent, a.agent) if swap else (a.agent, b.agent)
        _, record = play_hand(game, seat_agents, rng)

        for seat in (0, 1):
            participant = b if (seat == 0) == swap else a
            value = record.returns[seat]
            participant.record(value)
            if participant.adaptive and participant.tuner is not None:
                changes = participant.tuner.observe(value)
                if changes:
                    participant.adaptations.extend(changes)
                    participant.last_reason = changes[-1].reason

        net_b += record.returns[0] if swap else record.returns[1]
        net_a += record.returns[1] if swap else record.returns[0]

    return PairingResult(a=a.id, b=b.id, hands=hands, net_a=net_a, net_b=net_b)


def _build_notes(participants: list[SimParticipant], mode: str, variant: str) -> list[str]:
    notes = (
        ["Four agents play at the same table, with the button rotating each hand."]
        if variant == "holdem"
        else [
            "The smaller research games are two-player; four agents play in round-robin pairings."
        ]
    )
    if mode == "adaptive":
        notes.append(
            "Adaptive mode: agents with tuners use (1+1) hill climbing with step decay "
            "based on their net results. Opponent Model uses action frequencies, while "
            "Bandit uses hand returns. Learning or parameter changes do not guarantee better performance."
        )
        notes.append(
            "Note: poker results are noisy (single-hand standard deviation is ~1.4 chips). "
            "In short runs, differences between fixed and adaptive modes are usually not "
            "statistically significant; compare multiple seeds."
        )
    else:
        notes.append(
            "Fixed mode: parameters stay at their initial values and agents do not change strategy."
        )

    frozen = [p for p in participants if not p.tunable]
    if frozen and mode == "adaptive":
        labels = ", ".join(sorted({p.label for p in frozen}))
        notes.append(
            f"These agents have no tunable parameters and cannot adapt: {labels}. "
            "This is by design, as they use equilibrium or deterministic-optimal strategies."
        )
    if mode == "adaptive" and not any(
        p.adaptations or (p.adaptive and p.agent.learns_online)
        for p in participants
    ):
        notes.append(
            "No parameters changed: the observation window was not reached or the score difference "
            "was too small to justify a step."
        )
    return notes


__all__ = [
    "MODES",
    "PairingResult",
    "SimParticipant",
    "SimulationReport",
    "run_simulation",
]
