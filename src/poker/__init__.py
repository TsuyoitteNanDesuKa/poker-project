"""Educational poker project.

Packages:
    poker.core    -> card model, actions, limit poker engine, and game definitions
    poker.agents  -> AI agents (random, heuristic, minimax, MCTS)
    poker.explain -> coaching and explanations
    poker.match   -> agent comparisons and measurement runner
    poker.api     -> FastAPI web layer
"""

from poker.core.games import GAMES, get_game

__all__ = ["GAMES", "get_game"]
__version__ = "0.1.0"
