"""Kural tabanli (heuristic) ajan.

Poker ogretiminde ilk adim: "elim ne kadar guclu?" sorusunu sayisallastirmak.
Kart gucu 0..1 araligina normalize edilir ve iki esik degeriyle karar verilir:

* ``aggression`` : bahis/yukseltme olasiligi
* ``call_threshold``: gorme (call) olasiligi

Esikler disaridan verilebilir; bu, kombinatoryal testlerde parametre
kombinasyonlarini sistematik denememizi saglar.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from poker.agents.base import BaseAgent
from poker.core.actions import Action, ActionKind
from poker.core.cards import leduc_category
from poker.core.equity import estimate_equity
from poker.core.engine import LimitPokerState


@dataclass(frozen=True)
class HeuristicProfile:
    """Bir kural tabanli strateji profili."""

    aggression: tuple[float, float, float] = (0.05, 0.45, 0.95)
    call: tuple[float, float, float] = (0.0, 0.40, 0.95)
    raise_pair: float = 1.0

    def __post_init__(self) -> None:
        for probs in (self.aggression, self.call):
            if len(probs) != 3:
                raise ValueError("profil 3 esik icermeli (dusuk/orta/yuksek)")
            if any(not 0.0 <= p <= 1.0 for p in probs):
                raise ValueError("olasiliklar 0..1 araliginda olmali")
        if not 0.0 <= self.raise_pair <= 1.0:
            raise ValueError("raise_pair 0..1 araliginda olmali")


STRENGTH_LABELS = ("low", "medium", "high")

TIGHT_PASSIVE_PROFILE = HeuristicProfile(
    aggression=(0.0, 0.08, 0.30),
    call=(0.0, 0.15, 0.55),
    raise_pair=0.55,
)
LOOSE_AGGRESSIVE_PROFILE = HeuristicProfile(
    aggression=(0.30, 0.72, 0.98),
    call=(0.30, 0.75, 0.98),
    raise_pair=1.0,
)


@dataclass
class HeuristicAgent(BaseAgent):
    key = "heuristic"
    label_tr = "Heuristic (Tight-Aggressive)"
    description_tr = (
        "Uses hand-strength thresholds to make decisions: bets strong hands, "
        "plays medium-strength hands cautiously, and weak hands conservatively."
    )
    profile: HeuristicProfile = field(default_factory=HeuristicProfile)
    call_equity_samples: int = 0
    price_sensitive_medium_call: bool = False
    late_position_medium_raise: bool = False
    board_pair_medium_raise: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.call_equity_samples, int)
            or isinstance(self.call_equity_samples, bool)
            or self.call_equity_samples < 0
        ):
            raise ValueError("call_equity_samples must be a non-negative integer")
        if not isinstance(self.price_sensitive_medium_call, bool):
            raise ValueError("price_sensitive_medium_call must be a boolean")
        if not isinstance(self.late_position_medium_raise, bool):
            raise ValueError("late_position_medium_raise must be a boolean")
        if not isinstance(self.board_pair_medium_raise, bool):
            raise ValueError("board_pair_medium_raise must be a boolean")

    def hand_strength(self, state: LimitPokerState, player: int) -> tuple[float, bool]:
        """El gucunu 0..1 araligina indirger; ikinci deger cift mi bilgisini verir."""
        if state.rules.showdown == "five_of_seven":
            return self._holdem_strength(state, player)

        card = state.private_card(player)
        public = state.revealed_public_cards
        if public and state.rules.showdown == "pair":
            category, _rank = leduc_category(card, public[0])
            if category == 1:
                return 1.0, True
        # 11=J, 12=Q, 13=K -> 0.0, 0.5, 1.0
        return (card.rank - 11) / 2.0, False

    def _holdem_strength(self, state: LimitPokerState, player: int) -> tuple[float, bool]:
        """Texas Hold'em el gucu: preflop Chen benzeri, postflop kategori tabanli."""
        private = list(state.hole_cards(player))
        public = list(state.revealed_public_cards)

        if len(public) >= 3:
            from poker.core.hand_eval import best_five

            score = best_five([*private, *public])
            category = score[0]
            table = (0.18, 0.45, 0.60, 0.76, 0.86, 0.91, 0.95, 0.98, 1.0)
            strength = table[category]
            # Yuksek kartta kicker kalitesini de hesaba kat.
            if category == 0:
                strength += (score[1] - 2) / 12 * 0.12
            return min(1.0, strength), category >= 1

        # Preflop: iki kartin rankina dayali basit Chen benzeri olcek.
        ranks = sorted((card.rank for card in private), reverse=True)
        high = ranks[0]
        low = ranks[1]
        base = (high - 2) / 12 * 0.6 + (low - 2) / 12 * 0.25
        is_pair = high == low
        if is_pair:
            base = 0.45 + (high - 2) / 12 * 0.35
        suited = private[0].suit == private[1].suit
        if suited:
            base += 0.05
        if high - low == 1:
            base += 0.04
        return min(1.0, max(0.0, base)), is_pair

    def _bucket(self, strength: float) -> int:
        if strength < 0.25:
            return 0
        if strength < 0.75:
            return 1
        return 2

    def _call_is_below_pot_odds(
        self, state: LimitPokerState, player: int, rng: random.Random
    ) -> bool:
        if (
            not self.call_equity_samples
            or state.rules.showdown != "five_of_seven"
            or state.round_index == 0
            or state.to_call <= 0
        ):
            return False
        equity = estimate_equity(
            state,
            player,
            samples=self.call_equity_samples,
            seed=rng.randrange(1 << 30),
        )
        pot_odds = state.to_call / (state.pot + state.to_call)
        return equity <= pot_odds

    def _call_probability(
        self, state: LimitPokerState, bucket: int, profile: HeuristicProfile
    ) -> float:
        probability = profile.call[bucket]
        if not self.price_sensitive_medium_call or bucket != 1 or state.to_call <= 0:
            return probability

        pot_odds = state.to_call / (state.pot + state.to_call)
        if pot_odds <= 0.20:
            return 0.70
        if pot_odds >= 0.40:
            return 0.10
        return probability

    def _raise_probability(
        self,
        state: LimitPokerState,
        player: int,
        bucket: int,
        is_pair: bool,
        profile: HeuristicProfile,
    ) -> float:
        if is_pair:
            if (
                self.board_pair_medium_raise
                and state.rules.showdown == "five_of_seven"
                and state.round_index > 0
                and bucket == 1
            ):
                from poker.core.hand_eval import ONE_PAIR, best_five

                private = state.hole_cards(player)
                score = best_five([*private, *state.revealed_public_cards])
                if score[0] == ONE_PAIR and all(card.rank != score[1] for card in private):
                    return profile.aggression[bucket]
            return profile.raise_pair

        probability = profile.aggression[bucket]
        if (
            not self.late_position_medium_raise
            or state.rules.showdown != "five_of_seven"
            or state.round_index != 0
            or bucket != 1
        ):
            return probability

        first_actor = state.rules.first_actor(0, state.deal.button)
        action_order = (player - first_actor) % state.rules.num_players
        if action_order >= state.rules.num_players // 2:
            return min(1.0, probability + 0.20)
        return probability

    def act(self, state: LimitPokerState, player: int, rng: random.Random) -> Action:
        return self.act_with_profile(state, player, rng, self.profile)

    def act_with_profile(
        self,
        state: LimitPokerState,
        player: int,
        rng: random.Random,
        profile: HeuristicProfile,
    ) -> Action:
        legal = state.legal_actions()
        if not legal:
            raise RuntimeError("terminal durumda aksiyon istenemez")

        strength, is_pair = self.hand_strength(state, player)
        bucket = self._bucket(strength)
        aggressive = [a for a in legal if a.kind in (ActionKind.BET, ActionKind.RAISE)]
        calls = [a for a in legal if a.kind is ActionKind.CALL]
        checks = [a for a in legal if a.kind is ActionKind.CHECK]
        folds = [a for a in legal if a.kind is ActionKind.FOLD]

        if aggressive:
            p_raise = self._raise_probability(state, player, bucket, is_pair, profile)
            if rng.random() < p_raise:
                return aggressive[-1]  # en buyuk yukseltme
            if calls and rng.random() < self._call_probability(state, bucket, profile):
                if folds and self._call_is_below_pot_odds(state, player, rng):
                    return folds[0]
                return calls[0]
            if folds:
                return folds[0]
            if checks:
                return checks[0]
            return calls[0]

        if calls:
            if rng.random() < self._call_probability(state, bucket, profile):
                if folds and self._call_is_below_pot_odds(state, player, rng):
                    return folds[0]
                return calls[0]
            if folds:
                return folds[0]
            return calls[0]

        if checks:
            return checks[0]

        return legal[0]

    def rationale(self, state: LimitPokerState, player: int, action: Action) -> str:
        strength, is_pair = self.hand_strength(state, player)
        bucket = self._bucket(strength)
        label = STRENGTH_LABELS[bucket]
        if is_pair:
            label = "pair (matching a community card)"
        return (
            f"Hand strength was measured at {strength:.2f} ({label}); "
            f"the action was selected using the profile's {action.kind.value} threshold."
        )


@dataclass
class TightPassiveAgent(HeuristicAgent):
    key = "tight_passive"
    label_tr = "Tight-Passive"
    description_tr = "Plays cautiously with weak and medium hands and seeks value with strong hands."
    profile: HeuristicProfile = field(default_factory=lambda: TIGHT_PASSIVE_PROFILE)


@dataclass
class LooseAggressiveAgent(HeuristicAgent):
    key = "loose_aggressive"
    label_tr = "Loose-Aggressive"
    description_tr = "Plays a wider range of hands and frequently bets and raises."
    profile: HeuristicProfile = field(default_factory=lambda: LOOSE_AGGRESSIVE_PROFILE)
