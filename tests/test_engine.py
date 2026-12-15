"""Motor testleri: yasal aksiyon kurallari, para korunumu ve durum degismezligi.

Bu dosya, ISTQB CTFL'deki **durum gecis (state transition)** ve **karar
tablosu (decision table)** tekniklerinin motor uzerindeki karsiligidir.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from poker.core.actions import Action, ActionKind
from poker.core.engine import Deal, IllegalActionError, PokerRules, replay_history
from poker.core.games import HOLDEM, KUHN, LEDUC
from tests.helpers import iter_tree, kuhn_deal, leduc_deal


# --- dagitim dogrulama -------------------------------------------------
def test_deal_rejects_duplicate_cards():
    card = KUHN.rules.deck[0]
    with pytest.raises(ValueError):
        from poker.core.engine import Deal

        Deal(private=(card, card))


def test_deal_requires_two_private_cards():
    from poker.core.engine import Deal

    with pytest.raises(ValueError):
        Deal(private=(KUHN.rules.deck[0],))


@pytest.mark.parametrize("button", [-1, 2])
def test_deal_rejects_button_outside_player_range(button):
    from poker.core.engine import Deal

    with pytest.raises(ValueError, match="button"):
        Deal(private=tuple(KUHN.rules.deck[:2]), button=button)


def test_rules_validate_configuration():
    with pytest.raises(ValueError):
        PokerRules(
            name="x",
            ante=0,
            bet_sizes=(1,),
            max_raises_per_round=0,
            public_cards=0,
            deck=tuple(KUHN.rules.deck),
            showdown="high_card",
        )
    with pytest.raises(ValueError):
        PokerRules(
            name="x",
            ante=1,
            bet_sizes=(1,),
            max_raises_per_round=0,
            public_cards=0,
            deck=tuple(KUHN.rules.deck),
            showdown="pair",  # public kart yok -> gecersiz
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"blinds": (0, 2)},
        {"bet_sizes": (0, 0, 0, 0)},
        {"first_to_act": (4, 0, 0, 0)},
        {"public_cards_by_round": (0, 4, 3, 5)},
        {"deck": tuple(HOLDEM.rules.deck[:12])},
    ],
)
def test_rules_reject_invalid_boundary_configuration(changes):
    with pytest.raises(ValueError):
        replace(HOLDEM.rules, **changes)


def test_rules_reject_empty_bet_sizes():
    with pytest.raises(ValueError):
        replace(
            KUHN.rules,
            bet_sizes=(),
            first_to_act=None,
            public_cards_by_round=None,
            round_names=None,
        )


def test_rules_allow_equal_blinds_and_repeated_public_card_counts():
    rules = replace(
        HOLDEM.rules,
        blinds=(2, 2),
        public_cards_by_round=(0, 3, 3, 5),
        first_to_act=(0, 0, 0, 0),
    )
    assert rules.blinds == (2, 2)


def test_rules_accept_smallest_positive_bet_size():
    assert replace(KUHN.rules, bet_sizes=(1,)).bet_sizes == (1,)


def test_rules_allow_deck_with_exactly_enough_cards():
    needed = (
        HOLDEM.rules.player_count * HOLDEM.rules.cards_per_player
        + HOLDEM.rules.public_cards
    )
    rules = replace(HOLDEM.rules, deck=HOLDEM.rules.deck[:needed])
    assert len(rules.deck) == needed


def test_starting_bets_follow_blinds_and_button():
    assert KUHN.rules.starting_bets() == (0, 0)
    assert LEDUC.rules.starting_bets() == (0, 0)

    for button in range(HOLDEM.rules.num_players):
        expected = [0] * HOLDEM.rules.num_players
        expected[button] = HOLDEM.rules.blinds[0]
        expected[(button + 1) % HOLDEM.rules.num_players] = HOLDEM.rules.blinds[1]
        assert HOLDEM.rules.starting_bets(button) == tuple(expected)

    assert HOLDEM.rules.starting_bets() == (1, 2, 0, 0)


def test_blind_contributions_base_bet_and_default_first_actor():
    assert HOLDEM.rules.starting_contributions() == (1, 2, 0, 0)
    assert [HOLDEM.rules.base_bet(round_index) for round_index in range(4)] == [
        2,
        0,
        0,
        0,
    ]
    assert HOLDEM.rules.first_actor(0) == 2
    no_schedule = replace(KUHN.rules, first_to_act=None)
    assert no_schedule.first_actor(0) == 0


def test_deal_hole_cards_rejects_player_equal_to_player_count():
    deal = Deal(
        private=tuple(HOLDEM.rules.deck[:8]),
        cards_per_player=2,
        num_players=4,
    )
    with pytest.raises(IndexError):
        deal.hole_cards(deal.num_players)


def test_action_constructors_preserve_call_and_raise_amounts():
    assert Action.call(3).amount == 3
    assert Action.raise_to(5).amount == 5


# --- yasal aksiyon kurallari (karar tablosu) ---------------------------
def test_check_is_illegal_when_facing_a_bet():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    state = state.apply(Action.bet(1))
    with pytest.raises(IllegalActionError):
        state.apply(Action.check())


def test_call_is_illegal_when_nothing_to_call():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    with pytest.raises(IllegalActionError):
        state.apply(Action.call(1))


def test_fold_is_illegal_when_nothing_to_call():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    with pytest.raises(IllegalActionError):
        state.apply(Action.fold())


def test_bet_is_illegal_when_bet_already_open():
    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1))
    with pytest.raises(IllegalActionError):
        state.apply(Action.bet(1))


def test_kuhn_has_no_raises():
    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1))
    kinds = {a.kind for a in state.legal_actions()}
    assert ActionKind.RAISE not in kinds


def test_leduc_raise_limit_is_enforced():
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    state = state.apply(Action.bet(2))  # p1 bahis
    state = state.apply(Action.raise_to(2))  # p0 yukselti
    state = state.apply(Action.raise_to(2))  # p1 yukselti (limit doldu)
    kinds = {a.kind for a in state.legal_actions()}
    assert ActionKind.RAISE not in kinds
    assert ActionKind.CALL in kinds


def test_action_after_terminal_raises():
    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1))
    state = state.apply(Action.fold())
    assert state.is_terminal
    with pytest.raises(IllegalActionError):
        state.apply(Action.check())


def test_apply_rejects_action_outside_legal_set():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    with pytest.raises(IllegalActionError):
        state.apply(Action(ActionKind.CALL, 999))


# --- durum degismezligi ------------------------------------------------
def test_apply_returns_new_state_and_leaves_original_untouched():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    after = state.apply(Action.check())
    assert state.history == ()
    assert after.history == (Action.check(),)
    assert state.current_player() == 0
    assert after.current_player() == 1


def test_states_are_hashable_and_comparable():
    deal = kuhn_deal(13, 11)
    a = KUHN.state_from_deal(deal).apply(Action.check())
    b = KUHN.state_from_deal(deal).apply(Action.check())
    assert a == b
    assert len({a, b}) == 1


# --- para korunumu -----------------------------------------------------
@pytest.mark.parametrize(
    ("game", "deal"),
    [
        (KUHN, kuhn_deal(13, 12)),
        (LEDUC, leduc_deal(13, 12, 11)),
    ],
)
def test_every_terminal_state_is_zero_sum(game, deal):
    terminals = [s for s in iter_tree(game.state_from_deal(deal)) if s.is_terminal]
    assert terminals, "agacta terminal durum olmali"
    for terminal in terminals:
        returns = terminal.returns()
        assert sum(returns) == pytest.approx(0.0)
        assert terminal.pot == sum(terminal.contributions)


def test_returns_is_only_available_at_terminal():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    with pytest.raises(ValueError):
        state.returns()


def test_pot_equals_sum_of_contributions_at_every_node():
    for state in iter_tree(LEDUC.state_from_deal(leduc_deal(13, 12, 11))):
        assert state.pot == sum(state.contributions)


def test_terminal_nodes_have_no_legal_actions():
    for state in iter_tree(LEDUC.state_from_deal(leduc_deal(13, 12, 11))):
        if state.is_terminal:
            assert state.legal_actions() == ()
            assert state.current_player() == -1


# --- bilgi kumesi ------------------------------------------------------
def test_information_set_hides_opponent_card():
    deal_a = kuhn_deal(13, 11)
    deal_b = kuhn_deal(13, 12)
    key_a = KUHN.state_from_deal(deal_a).information_set(0)
    key_b = KUHN.state_from_deal(deal_b).information_set(0)
    assert key_a == key_b  # ayni kartima sahibim, rakip farkli


def test_information_set_differs_with_own_card():
    key_k = KUHN.state_from_deal(kuhn_deal(13, 11)).information_set(0)
    key_j = KUHN.state_from_deal(kuhn_deal(11, 13)).information_set(0)
    assert key_k != key_j


def test_leduc_public_card_enters_information_set_only_after_reveal():
    deal = leduc_deal(13, 11, 12)
    preflop = LEDUC.state_from_deal(deal)
    assert preflop.revealed_public_cards == ()
    assert "p-" in preflop.information_set(0)

    postflop = preflop.apply(Action.check()).apply(Action.check())
    assert len(postflop.revealed_public_cards) == 1
    assert "p12" in postflop.information_set(0)


# --- determinizasyon ---------------------------------------------------
def test_consistent_deals_keep_own_card_and_revealed_board():
    deal = leduc_deal(13, 11, 12)
    state = LEDUC.state_from_deal(deal)
    worlds = LEDUC.consistent_deals(state, 0)
    assert worlds
    for world in worlds:
        assert world.private[0].rank == 13

    postflop = state.apply(Action.check()).apply(Action.check())
    worlds = LEDUC.consistent_deals(postflop, 0)
    assert worlds
    for world in worlds:
        assert world.private[0].rank == 13
        assert world.public[0].rank == 12


def test_consistent_deals_marginal_distribution_matches_combinatorics():
    """Kuhn: rakip eli kalan iki karttan esit olasilikla gelir (2'de 1)."""
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    worlds = KUHN.consistent_deals(state, 0)
    opponents = sorted(w.private[1].rank for w in worlds)
    assert opponents == [11, 12]  # Q ve J esit agirlikta


def test_consistent_deals_for_leduc_round_one_respects_rank_counts():
    """Bende K varken destede 2xJ, 2xQ, 1xK kalir (kart kimligi duzeyinde)."""
    state = LEDUC.state_from_deal(leduc_deal(13, 11, 12))
    worlds = LEDUC.consistent_deals(state, 0)
    opponent_ranks = sorted(w.private[1].rank for w in worlds)
    # 2 olasi "benim kartim" x 5 olasi rakip karti x 4 olasi public kart
    assert len(worlds) == 2 * 5 * 4
    assert opponent_ranks.count(11) == 2 * 2 * 4  # 2 J kaldi
    assert opponent_ranks.count(12) == 2 * 2 * 4  # 2 Q kaldi
    assert opponent_ranks.count(13) == 2 * 1 * 4  # 1 K kaldi


# --- gecmis cozumleme --------------------------------------------------
def test_replay_history_counts_contributions():
    progress = replay_history(LEDUC.rules, (Action.bet(2), Action.call(2)))
    assert progress.paid == (3, 3)  # ante 1 + bahis 2


def test_action_actors_tracks_who_acted():
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    state = state.apply(Action.check()).apply(Action.bet(1))
    assert state.action_actors() == (0, 1)


# --- savunma katmani: gecmis dogrudan cozumlenirken reddedilmeli -------
@pytest.mark.parametrize(
    "history",
    [
        (Action.check(), Action.check(), Action.check()),
        (Action.call(1),),
        (Action.fold(),),
        (Action.bet(1), Action.bet(1)),
        (Action.bet(1), Action.raise_to(1)),
        (Action.bet(1), Action.fold(), Action.check()),
    ],
)
def test_replay_history_rejects_illegal_sequences(history):
    with pytest.raises(IllegalActionError):
        replay_history(KUHN.rules, history)


def test_replay_history_rejects_non_action_entries():
    with pytest.raises(IllegalActionError):
        replay_history(KUHN.rules, ("check",))  # type: ignore[arg-type]


def test_raise_requires_an_open_bet():
    with pytest.raises(IllegalActionError):
        replay_history(LEDUC.rules, (Action.raise_to(2),))
