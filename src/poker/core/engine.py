"""Genel limit poker motoru.

Tasarim ilkeleri
----------------
1. **Saf (pure) gecisler**: ``LimitPokerState`` degismezdir; ``apply`` yeni bir
   durum dondurur. Durum = (dagitim, gecmis). Bu sayede MCTS, CFR ve testler
   ayni nesneyi guvenle paylasabilir.
2. **Gecmisten turetim**: Katkilar, pot, sira kimde, yasal aksiyonlar gibi tum
   bilgiler yalnizca ``(rules, deal, history)`` ucluesunden hesaplanir. Tek bir
   kaynak (single source of truth) vardir; testlerde tutarlilik kolay dogrulanir.
3. **Hatali aksiyonlar sessizce yutulmaz**: ``IllegalActionError`` firlatilir.

Limit bahis kurali
-----------------------------
* Her oyuncu basta ``ante`` oder; blindler button'a gore yerlestirilir.
* Aksiyon sirasi aktif oyuncular arasinda donguseldir.
* ``BET`` = turun bahis buyuklugu, ``RAISE`` = esitle + bahis buyuklugu.
* Tur; ``CHECK-CHECK`` veya ``CALL`` ile kapanir. ``FOLD`` eli bitirir.
* Tur basina en fazla ``max_raises_per_round`` adet yukseltme yapilabilir.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from functools import lru_cache

from poker.core.actions import Action, ActionKind
from poker.core.cards import Card, leduc_category
from poker.core.hand_eval import best_five


class IllegalActionError(Exception):
    """Oyuncunun yasal olmayan bir aksiyon denemesi."""


@dataclass(frozen=True)
class Deal:
    """Bir elin kart dagitimi: oyuncu basina ozel kartlar + acik (public) kartlar.

    ``private`` **oyuncuya gore gruplanmis** duz bir tuple'dir:
    ``(p0_kart1, p0_kart2, p1_kart1, p1_kart2)``.
    Kuhn/Leduc'de oyuncu basina 1 kart (``cards_per_player=1``),
    Texas Hold'em'de 2 kart (``cards_per_player=2``).
    """

    private: tuple[Card, ...]
    public: tuple[Card, ...] = ()
    cards_per_player: int = 1
    num_players: int = 2
    button: int = 0

    def __post_init__(self) -> None:
        if self.cards_per_player < 1:
            raise ValueError("cards_per_player pozitif olmali")
        if self.num_players < 2:
            raise ValueError("num_players en az 2 olmali")
        if not 0 <= self.button < self.num_players:
            raise ValueError("button gecerli bir koltuk olmali")
        if len(self.private) != self.num_players * self.cards_per_player:
            raise ValueError(
                f"{self.num_players} oyuncu icin "
                f"{self.num_players * self.cards_per_player} ozel kart olmali, "
                f"{len(self.private)} alindi"
            )
        all_cards = self.private + self.public
        if len(set(all_cards)) != len(all_cards):
            raise ValueError("dagitimda ayni kart iki kez olamaz")

    def hole_cards(self, player: int) -> tuple[Card, ...]:
        """Bir oyuncunun ozel kartlari."""
        if not 0 <= player < self.num_players:
            raise IndexError("player gecerli bir koltuk olmali")
        start = player * self.cards_per_player
        return self.private[start : start + self.cards_per_player]


SHOWDOWN_HIGH_CARD = "high_card"
SHOWDOWN_PAIR = "pair"
SHOWDOWN_FIVE_OF_SEVEN = "five_of_seven"


@dataclass(frozen=True)
class PokerRules:
    """Bir poker varyantinin kurallari (oyun agacini tamamen belirler).

    Limit poker icin ante **veya** blind kullanilir:

    * ``ante``: her oyuncu basta esit miktar oder (Kuhn, Leduc).
    * ``blinds``: ``(small, big)``; button small blind, sonraki koltuk big blind olur.
      ``first_to_act`` degerleri button'dan itibaren koltuk ofsetleridir.

    ``public_cards_by_round``: her turda **gorunen** toplam public kart sayisi
    (kumulatif). Ornek Texas Hold'em: ``(0, 3, 4, 5)`` = preflop 0, flop 3,
    turn 4, river 5. Verilmezse eski davranis korunur (tur basina 1 kart).
    """

    name: str
    bet_sizes: tuple[int, ...]
    max_raises_per_round: int
    deck: tuple[Card, ...]
    showdown: str
    ante: int = 0
    blinds: tuple[int, int] | None = None
    public_cards: int = 0
    public_cards_by_round: tuple[int, ...] | None = None
    first_to_act: tuple[int, ...] | None = None
    round_names: tuple[str, ...] | None = None
    cards_per_player: int = 1
    player_count: int = 2
    description: str = ""

    def __post_init__(self) -> None:
        if self.ante < 0:
            raise ValueError("ante negatif olamaz")
        if self.blinds is None and self.ante <= 0:
            raise ValueError("ante ya da blinds tanimlanmali")
        if self.blinds is not None:
            small, big = self.blinds
            if not 0 < small <= big:
                raise ValueError("blinds (small, big) ve 0 < small <= big olmali")
            if self.ante > 0:
                raise ValueError("ante ve blinds ayni anda kullanilamaz")
        if not self.bet_sizes or any(size <= 0 for size in self.bet_sizes):
            raise ValueError("bet_sizes bos olamaz ve pozitif olmali")
        if self.max_raises_per_round < 0:
            raise ValueError("max_raises_per_round negatif olamaz")
        if self.showdown not in (SHOWDOWN_HIGH_CARD, SHOWDOWN_PAIR, SHOWDOWN_FIVE_OF_SEVEN):
            raise ValueError(f"bilinmeyen showdown tipi: {self.showdown}")
        if self.showdown == SHOWDOWN_PAIR and self.public_cards < 1:
            raise ValueError("'pair' showdown icin en az bir public kart gerekir")
        if self.showdown == SHOWDOWN_FIVE_OF_SEVEN and self.public_cards != 5:
            raise ValueError("'five_of_seven' showdown icin tam 5 public kart gerekir")
        if self.public_cards_by_round is not None:
            if len(self.public_cards_by_round) != len(self.bet_sizes):
                raise ValueError("public_cards_by_round, bet_sizes ile ayni uzunlukta olmali")
            if any(n < 0 for n in self.public_cards_by_round):
                raise ValueError("public_cards_by_round negatif olamaz")
            schedule = self.public_cards_by_round
            if any(b < a for a, b in zip(schedule, schedule[1:])):
                raise ValueError("public_cards_by_round kumulatif olmali (azalamaz)")
            if schedule[-1] != self.public_cards:
                raise ValueError("public_cards_by_round'un son degeri public_cards'a esit olmali")
        if self.first_to_act is not None:
            if len(self.first_to_act) != len(self.bet_sizes):
                raise ValueError("first_to_act, bet_sizes ile ayni uzunlukta olmali")
            if any(not 0 <= player < self.player_count for player in self.first_to_act):
                raise ValueError("first_to_act player_count araliginda olmali")
        if self.round_names is not None and len(self.round_names) != len(self.bet_sizes):
            raise ValueError("round_names, bet_sizes ile ayni uzunlukta olmali")
        if self.cards_per_player < 1:
            raise ValueError("cards_per_player pozitif olmali")
        if self.player_count < 2:
            raise ValueError("player_count en az 2 olmali")
        needed = self.player_count * self.cards_per_player + self.public_cards
        if needed > len(self.deck):
            raise ValueError(
                f"deste yetersiz: {needed} kart gerekli, destede {len(self.deck)} var"
            )

    @property
    def num_players(self) -> int:
        return self.player_count

    @property
    def num_rounds(self) -> int:
        return len(self.bet_sizes)

    @property
    def uses_blinds(self) -> bool:
        return self.blinds is not None

    def starting_contributions(self, button: int = 0) -> tuple[int, ...]:
        """El basinda zorunlu katkilar (ante ya da button'a gore blind)."""
        if self.blinds is not None:
            paid = [0] * self.num_players
            paid[button] = self.blinds[0]
            paid[(button + 1) % self.num_players] = self.blinds[1]
            return tuple(paid)
        return (self.ante,) * self.num_players

    def starting_bets(self, button: int = 0) -> tuple[int, ...]:
        """0. tur basinda ortada duran zorunlu bahisler."""
        return self.starting_contributions(button) if self.blinds else (0,) * self.num_players

    @property
    def starting_aggressive(self) -> int:
        """BB zorunlu bahis sayilir; preflop'ta yukseltme sayaci 1'den baslar."""
        return 1 if self.blinds is not None else 0

    def base_bet(self, round_index: int) -> int:
        """O turda zaten ortada olan zorunlu miktar (blinds nedeniyle)."""
        if self.blinds is not None and round_index == 0:
            return self.blinds[1]
        return 0

    def first_actor(self, round_index: int, button: int = 0) -> int:
        offset = self.first_to_act[round_index] if self.first_to_act is not None else 0
        return (button + offset) % self.num_players

    def revealed_public_count(self, round_index: int) -> int:
        """O turda gorunen public kart sayisi (terminal durumda da guvenli)."""
        if self.public_cards_by_round is not None:
            index = min(round_index, len(self.public_cards_by_round) - 1)
            return self.public_cards_by_round[index]
        return min(round_index, self.public_cards)


@dataclass(frozen=True)
class _Progress:
    """Gecmisin cozumlenmis hali (motor ic kullanimi)."""

    paid: tuple[int, ...]
    bets: tuple[int, ...]
    to_act: int
    round_index: int
    aggressive: int
    acted: tuple[int, ...]
    folded: int | None
    folded_players: tuple[int, ...]
    terminal: bool

    @property
    def checks(self) -> int:
        """Geriye donuk uyumluluk: bu turda pas gecen oyuncu sayisi."""
        return len(self.acted)


def _owed(bets: tuple[int, ...], player: int) -> int:
    return max(bets) - bets[player]


def replay_history(
    rules: PokerRules, history: tuple[Action, ...], button: int = 0
) -> _Progress:
    """Aksiyon gecmisini dogrulayarak cozumler.

    Yasal olmayan bir aksiyon varsa ``IllegalActionError`` firlatir.
    Sonuc yalnizca (kurallar, gecmis) ciftine baglidir; bu yuzden onbellege
    alinir ve CFR/MCTS gibi cok tekrar eden dongulerde buyuk hiz kazanci saglar.
    """
    return _replay_cached(rules, history, button)


@lru_cache(maxsize=8192)
def _replay_cached(
    rules: PokerRules, history: tuple[Action, ...], button: int
) -> _Progress:
    paid = list(rules.starting_contributions(button))
    bets = list(
        rules.starting_bets(button)
    )
    to_act = rules.first_actor(0, button)
    round_index = 0
    aggressive = rules.starting_aggressive
    acted: set[int] = set()
    folded_players: set[int] = set()
    terminal = False

    for index, action in enumerate(history):
        if terminal:
            raise IllegalActionError(
                f"Action {index}: the hand is already over; no further actions can be added."
            )
        if not isinstance(action, Action):
            raise IllegalActionError(f"Action {index} must be an Action.")

        bet_size = rules.bet_sizes[round_index]
        owed = _owed(tuple(bets), to_act)
        kind = action.kind

        if kind is ActionKind.CHECK and owed != 0:
            raise IllegalActionError("Check is only legal when there is nothing to call.")
        if kind is ActionKind.BET and owed != 0:
            raise IllegalActionError("Bet is only legal when there is nothing to call.")
        if kind is ActionKind.BET and aggressive != 0:
            raise IllegalActionError("There is already a bet this round; raise instead of betting.")
        if kind is ActionKind.CALL and owed == 0:
            raise IllegalActionError("There must be a bet to call.")
        if kind is ActionKind.FOLD and owed == 0:
            raise IllegalActionError("Folding is not legal when there is no bet to call.")
        if kind is ActionKind.RAISE:
            # owed == 0 durumunda yukseltme yalnizca BB'nin opsiyonu (preflop) icin yasaldir.
            if owed == 0 and aggressive == 0:
                raise IllegalActionError("There must be a bet before you can raise.")
            if aggressive > rules.max_raises_per_round:
                raise IllegalActionError("The raise limit for this round has been reached.")

        if kind is ActionKind.FOLD:
            folded_players.add(to_act)
            terminal = rules.num_players - len(folded_players) == 1
        elif kind is ActionKind.CHECK:
            acted.add(to_act)
        elif kind is ActionKind.CALL:
            paid[to_act] += owed
            bets[to_act] += owed
            acted.add(to_act)
        elif kind is ActionKind.BET:
            target = rules.base_bet(round_index) + bet_size
            delta = target - bets[to_act]
            paid[to_act] += delta
            bets[to_act] = target
            aggressive = 1
            acted = {to_act}  # bahis aksiyonu yeniden acar
        elif kind is ActionKind.RAISE:
            target = max(bets) + bet_size
            delta = target - bets[to_act]
            paid[to_act] += delta
            bets[to_act] = target
            aggressive += 1
            acted = {to_act}  # yukseltme aksiyonu yeniden acar
        elif kind is ActionKind.CALL:
            raise AssertionError("erisilemez")

        if terminal:
            continue

        active = set(range(rules.num_players)) - folded_players
        closes_round = active.issubset(acted) and len({bets[p] for p in active}) == 1
        if closes_round:
            round_index += 1
            bets = [0] * rules.num_players
            aggressive = 0
            acted = set()
            if round_index >= rules.num_rounds:
                terminal = True
            else:
                to_act = rules.first_actor(round_index, button)
                while to_act in folded_players:
                    to_act = (to_act + 1) % rules.num_players
        else:
            to_act = (to_act + 1) % rules.num_players
            while to_act in folded_players:
                to_act = (to_act + 1) % rules.num_players

    return _Progress(
        paid=tuple(paid),
        bets=tuple(bets),
        to_act=to_act,
        round_index=round_index,
        aggressive=aggressive,
        acted=tuple(sorted(acted)),
        folded=next(iter(folded_players)) if len(folded_players) == 1 else (
            min(folded_players) if folded_players else None
        ),
        folded_players=tuple(sorted(folded_players)),
        terminal=terminal,
    )


@lru_cache(maxsize=16)
def _all_deals(rules: PokerRules) -> tuple[Deal, ...]:
    """Tum olasi dagitimlari (chance outcomes) uretir.

    Kuhn: 3 karttan sirali 2'li -> 6 dagitim.
    Leduc: 6 karttan (ozel, ozel, public) -> 120 dagitim.
    """
    deck = list(rules.deck)
    deals: list[Deal] = []
    if rules.public_cards > 1 or rules.cards_per_player > 1:  # pragma: no cover
        raise ValueError("enumerate_deals yalnizca kucuk oyunlari destekler")
    for i, first in enumerate(deck):
        for j, second in enumerate(deck):
            if j == i:
                continue
            remaining = [c for k, c in enumerate(deck) if k not in (i, j)]
            if rules.public_cards == 0:
                deals.append(Deal(private=(first, second)))
            else:
                for public in remaining:
                    deals.append(Deal(private=(first, second), public=(public,)))
    return tuple(deals)


@dataclass(frozen=True)
class LimitPokerState:
    """Tek bir elin tam durumu: kurallar + dagitim + aksiyon gecmisi."""

    game: "LimitPoker"
    deal: Deal
    history: tuple[Action, ...] = ()

    def __post_init__(self) -> None:
        # Gecmisi hemen dogrula: gecersiz durumlar olusturulamaz.
        if self.deal.num_players != self.rules.num_players:
            raise ValueError("dagitimdaki oyuncu sayisi kurallarla uyusmuyor")
        if self.deal.cards_per_player != self.rules.cards_per_player:
            raise ValueError("dagitimdaki ozel kart sayisi kurallarla uyusmuyor")
        replay_history(self.game.rules, self.history, self.deal.button)

    # -- temel sorgular -------------------------------------------------
    @property
    def rules(self) -> PokerRules:
        return self.game.rules

    @property
    def progress(self) -> _Progress:
        return replay_history(self.rules, self.history, self.deal.button)

    @property
    def is_terminal(self) -> bool:
        return self.progress.terminal

    def current_player(self) -> int:
        """Siradaki oyuncu; el bittiyse -1."""
        progress = self.progress
        return -1 if progress.terminal else progress.to_act

    @property
    def round_index(self) -> int:
        return self.progress.round_index

    @property
    def pot(self) -> int:
        return sum(self.progress.paid)

    @property
    def contributions(self) -> tuple[int, ...]:
        return self.progress.paid

    @property
    def to_call(self) -> int:
        progress = self.progress
        if progress.terminal:
            return 0
        return _owed(progress.bets, progress.to_act)

    def legal_actions(self) -> tuple[Action, ...]:
        progress = self.progress
        if progress.terminal:
            return ()
        bet_size = self.rules.bet_sizes[progress.round_index]
        owed = _owed(progress.bets, progress.to_act)
        can_raise = progress.aggressive <= self.rules.max_raises_per_round

        if owed > 0:
            actions = [Action.fold(), Action.call(owed)]
            if can_raise:
                actions.append(Action.raise_to(bet_size))
            return tuple(actions)

        # Borc yok: bahis henuz acilmadiysa "bet", acildiysa (BB opsiyonu) "raise".
        if progress.aggressive == 0:
            return (Action.check(), Action.bet(bet_size))
        actions = [Action.check()]
        if can_raise:
            actions.append(Action.raise_to(bet_size))
        return tuple(actions)

    # -- gecis ----------------------------------------------------------
    def apply(self, action: Action) -> "LimitPokerState":
        """Aksiyonu uygular ve yeni durum dondurur. Yasal degilse hata verir."""
        legal = self.legal_actions()
        if action not in legal:
            raise IllegalActionError(
                f"'{action}' is not legal. Legal actions: {[str(a) for a in legal]}"
            )
        return LimitPokerState(self.game, self.deal, self.history + (action,))

    # -- kart gorunurlugu ----------------------------------------------
    @property
    def revealed_public_cards(self) -> tuple[Card, ...]:
        """Su ana kadar acilmis public kartlar.

        Leduc'de 1. tur kapandiginda public kart acilir; el 1. turda biterse
        public kart hic gorunmez. Texas Hold'em'de tur basina plan uygulanir:
        ``(0, 3, 4, 5)`` = preflop 0, flop 3, turn 4, river 5 kart.
        """
        count = self.rules.revealed_public_count(self.progress.round_index)
        return self.deal.public[: min(count, len(self.deal.public))]

    def private_card(self, player: int) -> Card:
        """Oyuncunun ilk ozel karti (Kuhn/Leduc icin tek kart)."""
        return self.deal.private[player * self.deal.cards_per_player]

    def hole_cards(self, player: int) -> tuple[Card, ...]:
        """Oyuncunun tum ozel kartlari."""
        return self.deal.hole_cards(player)

    @property
    def has_full_board(self) -> bool:
        """Tum public kartlar acildi mi (river) - equity hesabi icin."""
        return len(self.revealed_public_cards) == len(self.deal.public)

    def information_set(self, player: int) -> str:
        """Oyuncunun gozlemine dayali bilgi kumesi anahtari (CFR icin).

        Kuhn/Leduc'de renk odullendirmeyi etkilemez, bu yuzden yalnizca rank
        kullanilir. 7 kartli oyunlarda flos onemli oldugu icin kartin tam
        kimligi (rank + renk) anahtara girer.
        """
        own = self.deal.private[player]
        if self.rules.showdown == SHOWDOWN_FIVE_OF_SEVEN:
            own_key = "".join(f"{c.label}{c.suit.value}" for c in self.hole_cards(player))
            public = "-".join(f"{c.label}{c.suit.value}" for c in self.revealed_public_cards)
        else:
            own_key = str(own.rank)
            public = "-".join(str(c.rank) for c in self.revealed_public_cards)
        codes = "".join(a.code for a in self.history)
        return f"r{own_key}|p{public or '-'}|{codes}"

    def action_actors(self) -> tuple[int, ...]:
        """Gecmisteki her aksiyonu hangi oyuncunun yaptigini dondurur."""
        actors: list[int] = []
        for index in range(len(self.history)):
            actors.append(
                replay_history(self.rules, self.history[:index], self.deal.button).to_act
            )
        return tuple(actors)

    # -- sonuc ----------------------------------------------------------
    def showdown_winner(self) -> int | None:
        """Tek kazanan varsa koltuk numarasi; beraberlikte ``None``."""
        winners = self.showdown_winners()
        return winners[0] if len(winners) == 1 else None

    def showdown_winners(self) -> tuple[int, ...]:
        """En iyi eli paylasan oyuncularin koltuk numaralari."""
        if self.rules.showdown == SHOWDOWN_FIVE_OF_SEVEN:
            scores = [
                best_five([*self.hole_cards(player), *self.deal.public])
                for player in range(self.rules.num_players)
            ]
        elif self.rules.showdown == SHOWDOWN_HIGH_CARD:
            scores = [(self.hole_cards(player)[0].rank,) for player in range(self.rules.num_players)]
        else:
            public = self.deal.public[0]
            scores = [
                leduc_category(self.hole_cards(player)[0], public)
                for player in range(self.rules.num_players)
            ]
        active = set(range(self.rules.num_players)) - set(self.progress.folded_players)
        best = max(scores[player] for player in active)
        return tuple(sorted(player for player in active if scores[player] == best))

    def showdown_hand_label(self, player: int) -> str | None:
        """Return the English label for a player's best hand in a seven-card game."""
        if self.rules.showdown != SHOWDOWN_FIVE_OF_SEVEN:
            return None
        from poker.core.hand_eval import hand_label_tr

        return hand_label_tr(best_five([*self.hole_cards(player), *self.deal.public]))

    def returns(self) -> tuple[float, ...]:
        """Net kazanc/kayip (fiş cinsinden). Terminal degilse hata verir."""
        progress = self.progress
        if not progress.terminal:
            raise ValueError("returns() yalnizca terminal durumda cagrilabilir")
        active = set(range(self.rules.num_players)) - set(progress.folded_players)
        if len(active) == 1:
            winner = next(iter(active))
            returns = [-float(amount) for amount in progress.paid]
            returns[winner] += float(self.pot)
            return tuple(returns)

        if len({progress.paid[player] for player in active}) != 1:  # pragma: no cover
            raise RuntimeError("showdown'da katkilar esit olmali")
        winners = self.showdown_winners()
        share = self.pot / len(winners)
        return tuple(
            share - amount if player in winners else -float(amount)
            for player, amount in enumerate(progress.paid)
        )

    # -- gorunum --------------------------------------------------------
    def describe(self, viewer: int | None = None) -> dict:
        """Web arayuzu ve aciklama motoru icin JSON'a hazir ozet.

        ``viewer`` verilirse yalnizca o oyuncunun gorebildigi kartlar doner.
        """
        progress = self.progress
        show_all = viewer is None or progress.terminal

        def card_json(card: Card) -> dict:
            return {"rank": card.rank, "label": card.label, "suit": card.suit.value}

        if show_all:
            private = [
                [card_json(c) for c in self.hole_cards(player)]
                for player in range(self.rules.num_players)
            ]
        else:
            private = []
            for player in range(self.rules.num_players):
                if player == viewer:
                    private.append([card_json(c) for c in self.hole_cards(player)])
                else:
                    private.append([None] * self.rules.cards_per_player)

        return {
            "variant": self.rules.name,
            "round_index": progress.round_index,
            "num_rounds": self.rules.num_rounds,
            "round_names": list(self.rules.round_names)
            if self.rules.round_names
            else [f"Tur {i + 1}" for i in range(self.rules.num_rounds)],
            "blinds": list(self.rules.blinds) if self.rules.blinds else None,
            "num_players": self.rules.num_players,
            "button": self.deal.button,
            "ante": self.rules.ante,
            "pot": self.pot,
            "contributions": list(progress.paid),
            "to_call": self.to_call,
            "current_player": self.current_player(),
            "is_terminal": progress.terminal,
            "folded": progress.folded,
            "folded_players": list(progress.folded_players),
            "private": private,
            "public": [card_json(c) for c in self.revealed_public_cards],
            "public_total": len(self.deal.public),
            "history": [
                {"player": actor, "action": a.code, "label": a.label_tr}
                for actor, a in zip(self.action_actors(), self.history, strict=True)
            ],
            "legal_actions": [
                {"code": a.code, "label": a.label_tr, "kind": a.kind.value, "amount": a.amount}
                for a in self.legal_actions()
            ],
            "hands": (
                [
                    self.showdown_hand_label(player)
                    for player in range(self.rules.num_players)
                ]
                if progress.terminal
                else None
            ),
        }


@dataclass(frozen=True)
class LimitPoker:
    """Bir poker varyanti: dagitim uretimi ve baslangic durumu."""

    rules: PokerRules

    @property
    def num_players(self) -> int:
        return self.rules.num_players

    @property
    def enumerable(self) -> bool:
        """Tum dagitimlar numaralandirilabilir mi (kucuk oyunlar) yoksa ornekleme mi gerekir?"""
        return len(self.rules.deck) <= 8

    def enumerate_deals(self) -> tuple[Deal, ...]:
        """Tum olasi dagitimlar (CFR egitimi, determinizasyon ve test icin).

        52 kartli oyunlarda (Texas Hold'em) bu kume astronomik oldugu icin
        hata verir; ornekleme icin ``sample_consistent_deal`` kullanilmalidir.
        """
        if not self.enumerable:
            raise ValueError(
                f"'{self.rules.name}' icin tum dagitimlar numaralandirilamaz "
                f"({len(self.rules.deck)} kart). sample_consistent_deal() kullanin."
            )
        return _all_deals(self.rules)

    def sample_consistent_deal(
        self, state: LimitPokerState, viewer: int, rng: random.Random
    ) -> Deal:
        """Gozlemle tutarli **tek** bir dunya ornekler (buyuk desteler icin).

        ``viewer`` yalnizca kendi kartini ve acilmis public kartlari bilir;
        rakibin karti ve acilmamis board kartlari rastgele doldurulur.
        """
        rules = self.rules
        own = state.hole_cards(viewer)
        revealed = state.revealed_public_cards
        used = {*own, *revealed}
        pool = [card for card in rules.deck if card not in used]
        n = rules.cards_per_player
        hidden_count = rules.public_cards - len(revealed)
        # Tum desteyi karistirmak yerine yalnizca gereken kadar kart cekilir (O(k)).
        opponents_count = (rules.num_players - 1) * n
        picked = rng.sample(pool, opponents_count + hidden_count)
        private: list[Card] = []
        cursor = 0
        for player in range(rules.num_players):
            if player == viewer:
                private.extend(own)
            else:
                private.extend(picked[cursor : cursor + n])
                cursor += n
        hidden = tuple(picked[opponents_count:])
        return Deal(
            private=tuple(private),
            public=tuple(revealed) + hidden,
            cards_per_player=n,
            num_players=rules.num_players,
            button=state.deal.button,
        )

    def state_from_deal(self, deal: Deal, history: tuple[Action, ...] = ()) -> LimitPokerState:
        return LimitPokerState(self, deal, history)

    def initial_state(
        self, rng: random.Random | None = None, button: int | None = None
    ) -> LimitPokerState:
        """Rastgele (veya tohumlanmis) bir dagitimla yeni el baslatir."""
        pool = list(self.rules.deck)
        rng = rng if rng is not None else random.Random()
        rng.shuffle(pool)
        private_count = self.rules.num_players * self.rules.cards_per_player
        private = tuple(pool[:private_count])
        public = tuple(pool[private_count : private_count + self.rules.public_cards])
        if button is None:
            button = (
                rng.randrange(self.rules.num_players)
                if self.rules.blinds is not None
                else 0
            )
        return LimitPokerState(
            self,
            Deal(
                private=private,
                public=public,
                cards_per_player=self.rules.cards_per_player,
                num_players=self.rules.num_players,
                button=button,
            ),
        )

    def consistent_deals(self, state: LimitPokerState, viewer: int) -> tuple[Deal, ...]:
        """``viewer``in gozlemiyle tutarli tum dagitimlar (determinizasyon icin).

        Oyuncu kendi kartini ve acilmis public kartlari bilir; geri kalan her
        sey gizlidir. MCTS gibi eksik bilgi ajanlari bu kumeden ornekler.
        """
        own = state.hole_cards(viewer)[0].rank
        revealed_counts: dict[int, int] = {}
        for card in state.revealed_public_cards:
            revealed_counts[card.rank] = revealed_counts.get(card.rank, 0) + 1

        result = []
        for deal in self.enumerate_deals():
            if deal.hole_cards(viewer)[0].rank != own:
                continue
            counts: dict[int, int] = {}
            for card in deal.public[: len(state.revealed_public_cards)]:
                counts[card.rank] = counts.get(card.rank, 0) + 1
            if counts == revealed_counts:
                result.append(deal)
        return tuple(result)
