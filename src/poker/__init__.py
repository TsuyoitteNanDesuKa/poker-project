"""Egitim odakli poker projesi.

Katmanlar:
    poker.core    -> kart modeli, aksiyonlar, limit poker motoru ve oyun tanimlari
    poker.agents  -> AI ajanlari (rastgele, kural tabanli, minimax, MCTS)
    poker.explain -> ogretici aciklama motoru (Turkce)
    poker.match   -> ajan karsilastirma / olcum kosucusu
    poker.api     -> FastAPI web katmani
"""

from poker.core.games import GAMES, get_game

__all__ = ["GAMES", "get_game"]
__version__ = "0.1.0"
