"""Ajan kayit defteri.

Web arayuzu ve karsilastirma kosucusu ajanlari buradan isimle uretir.
Her ajanin fabrikasi sayesinde ayni ajan tipinden birden fazla masa
olusturulabilir (her biri kendi durumuyla).

Oyun bazli kisitlar:
    * ``cfr``    : yalnizca kucuk oyunlarda (Kuhn, Leduc). Texas Hold'em'de bilgi
                   kumesi sayisi patlar; guvenilir bir denge stratejisi cikmaz.
    * ``minimax``: yalnizca kucuk oyunlarda. Hold'em'de tam agac cok buyuk;
                   yaniltici sonuc verecegi icin sunulmaz.
"""

from __future__ import annotations

from collections.abc import Callable

from poker.agents.base import BaseAgent
from poker.agents.bandit import BanditAgent, ContextualBanditAgent
from poker.agents.cfr import CFRAgent, EpsilonNashAgent, get_cfr_agent
from poker.agents.equity_agent import EquityAgent
from poker.agents.heuristic import (
    HeuristicAgent,
    HeuristicProfile,
    LooseAggressiveAgent,
    TightPassiveAgent,
)
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.minimax import MinimaxAgent
from poker.agents.opponent_model import OpponentModelAgent
from poker.agents.random_agent import RandomAgent

AgentFactory = Callable[[], BaseAgent]


def agent_catalog(game_name: str = "leduc") -> dict[str, AgentFactory]:
    """Oyun icin kullanilabilir ajanlarin fabrika sozlugu."""
    from poker.core.games import get_game

    game = get_game(game_name)
    catalog: dict[str, AgentFactory] = {
        RandomAgent.key: RandomAgent,
        HeuristicAgent.key: HeuristicAgent,
        TightPassiveAgent.key: TightPassiveAgent,
        LooseAggressiveAgent.key: LooseAggressiveAgent,
        OpponentModelAgent.key: OpponentModelAgent,
        BanditAgent.key: BanditAgent,
        ContextualBanditAgent.key: ContextualBanditAgent,
        EquityAgent.key: EquityAgent,
        MCTSAgent.key: MCTSAgent,
        InformationSetMCTSAgent.key: InformationSetMCTSAgent,
    }
    if game.enumerable:
        iterations = 3000 if game.rules.name == "leduc" else 6000
        catalog[MinimaxAgent.key] = MinimaxAgent
        catalog[CFRAgent.key] = lambda: get_cfr_agent(game, iterations=iterations)
        catalog[EpsilonNashAgent.key] = lambda: EpsilonNashAgent(
            cfr=get_cfr_agent(game, iterations=iterations)
        )
    if game.rules.name == "holdem":
        from poker.agents.supervised_tree import SupervisedTreeAgent

        catalog[SupervisedTreeAgent.key] = SupervisedTreeAgent
    return catalog


def create_agent(key: str, game_name: str = "leduc") -> BaseAgent:
    catalog = agent_catalog(game_name)
    try:
        factory = catalog[key]
    except KeyError as exc:
        raise KeyError(f"Unknown agent '{key}'. Valid agents: {sorted(catalog)}") from exc
    return factory()


_META: dict[str, dict[str, str]] = {
    RandomAgent.key: {
        "key": RandomAgent.key,
        "label": RandomAgent.label_tr,
        "description": RandomAgent.description_tr,
    },
    HeuristicAgent.key: {
        "key": HeuristicAgent.key,
        "label": HeuristicAgent.label_tr,
        "description": HeuristicAgent.description_tr,
    },
    TightPassiveAgent.key: {
        "key": TightPassiveAgent.key,
        "label": TightPassiveAgent.label_tr,
        "description": TightPassiveAgent.description_tr,
    },
    LooseAggressiveAgent.key: {
        "key": LooseAggressiveAgent.key,
        "label": LooseAggressiveAgent.label_tr,
        "description": LooseAggressiveAgent.description_tr,
    },
    OpponentModelAgent.key: {
        "key": OpponentModelAgent.key,
        "label": OpponentModelAgent.label_tr,
        "description": OpponentModelAgent.description_tr,
    },
    BanditAgent.key: {
        "key": BanditAgent.key,
        "label": BanditAgent.label_tr,
        "description": BanditAgent.description_tr,
    },
    ContextualBanditAgent.key: {
        "key": ContextualBanditAgent.key,
        "label": ContextualBanditAgent.label_tr,
        "description": ContextualBanditAgent.description_tr,
    },
    EquityAgent.key: {
        "key": EquityAgent.key,
        "label": EquityAgent.label_tr,
        "description": EquityAgent.description_tr,
    },
    MCTSAgent.key: {
        "key": MCTSAgent.key,
        "label": MCTSAgent.label_tr,
        "description": MCTSAgent.description_tr,
    },
    InformationSetMCTSAgent.key: {
        "key": InformationSetMCTSAgent.key,
        "label": InformationSetMCTSAgent.label_tr,
        "description": InformationSetMCTSAgent.description_tr,
    },
    MinimaxAgent.key: {
        "key": MinimaxAgent.key,
        "label": MinimaxAgent.label_tr,
        "description": MinimaxAgent.description_tr,
    },
    CFRAgent.key: {
        "key": CFRAgent.key,
        "label": CFRAgent.label_tr,
        "description": CFRAgent.description_tr,
    },
    EpsilonNashAgent.key: {
        "key": EpsilonNashAgent.key,
        "label": EpsilonNashAgent.label_tr,
        "description": EpsilonNashAgent.description_tr,
    },
    "supervised_tree": {
        "key": "supervised_tree",
        "label": "Supervised Decision Tree",
        "description": (
            "Uses a compact decision tree trained to imitate the seeded heuristic policy."
        ),
    },
}


def agent_metadata(game_name: str = "leduc") -> list[dict[str, str]]:
    """Oyun icin sunulabilen ajanlarin gorunum bilgileri (UI icin)."""
    return [_META[key] for key in agent_catalog(game_name)]


# Geriye donuk uyumluluk: Leduc icin tam liste.
AGENT_METADATA: list[dict[str, str]] = agent_metadata("leduc")

__all__ = [
    "BaseAgent",
    "RandomAgent",
    "HeuristicAgent",
    "HeuristicProfile",
    "TightPassiveAgent",
    "LooseAggressiveAgent",
    "OpponentModelAgent",
    "BanditAgent",
    "ContextualBanditAgent",
    "EquityAgent",
    "MinimaxAgent",
    "MCTSAgent",
    "InformationSetMCTSAgent",
    "CFRAgent",
    "EpsilonNashAgent",
    "get_cfr_agent",
    "agent_catalog",
    "agent_metadata",
    "create_agent",
    "AGENT_METADATA",
]
