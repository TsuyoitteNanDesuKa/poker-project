"""Ajan testleri: yasallik, denge oracle'i ve kiyaslamali basari."""

from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from poker.agents import AGENT_METADATA, agent_catalog, create_agent
from poker.agents.bandit import BanditAgent
from poker.agents.cfr import CFRAgent, EpsilonNashAgent
from poker.agents.heuristic import (
    HeuristicAgent,
    HeuristicProfile,
    LooseAggressiveAgent,
    TightPassiveAgent,
)
from poker.agents.ismcts import InformationSetMCTSAgent
from poker.agents.minimax import MinimaxAgent
from poker.agents.mcts import MCTSAgent
from poker.agents.opponent_model import OpponentModelAgent
from poker.agents.random_agent import RandomAgent
from poker.core.actions import Action, ActionKind
from poker.core.cards import Card, Suit
from poker.core.engine import Deal
from poker.core.games import HOLDEM, KUHN, LEDUC
from poker.match.metrics import profile_exploitability, profile_value
from poker.match.runner import play_match
from tests.helpers import iter_tree, kuhn_deal

KUHN_GAME_VALUE = -1 / 18


def _cheap_agents() -> list:
    return [RandomAgent(), HeuristicAgent(), MinimaxAgent(), MCTSAgent(iterations=30)]


@pytest.mark.parametrize("agent", _cheap_agents(), ids=lambda a: a.key)
def test_agent_always_returns_legal_action(agent):
    rng = random.Random(11)
    checked = 0
    for deal in LEDUC.enumerate_deals()[:20]:
        for state in iter_tree(LEDUC.state_from_deal(deal)):
            if state.is_terminal:
                continue
            player = state.current_player()
            action = agent.act(state, player, rng)
            assert action in state.legal_actions()
            checked += 1
    assert checked > 50


def test_create_agent_rejects_unknown_key():
    with pytest.raises(KeyError):
        create_agent("yok-boyle-ajan", "kuhn")


def test_agent_metadata_matches_catalog():
    keys = {item["key"] for item in AGENT_METADATA}
    assert keys == {
        "random",
        "heuristic",
        "tight_passive",
        "loose_aggressive",
        "opponent_model",
        "bandit",
        "contextual_bandit",
        "minimax",
        "mcts",
        "ismcts",
        "cfr",
        "epsilon_nash",
        "contextual_bandit",
        "equity",
    }


def test_holdem_catalog_excludes_cfr_and_minimax():
    keys = set(agent_catalog("holdem"))
    assert keys == {
        "random",
        "heuristic",
        "tight_passive",
        "loose_aggressive",
        "opponent_model",
        "bandit",
        "contextual_bandit",
        "equity",
        "mcts",
        "ismcts",
        "supervised_tree",
    }


def test_heuristic_profile_validates_probabilities():
    with pytest.raises(ValueError):
        HeuristicProfile(aggression=(0.0, 1.5, 0.5))
    with pytest.raises(ValueError):
        HeuristicProfile(call=(0.0, 0.5))


def test_mcts_time_budget_completes_at_least_one_iteration(monkeypatch):
    from poker.agents import mcts

    times = iter((0.0, 0.001, 0.003))
    monkeypatch.setattr(mcts, "perf_counter", lambda: next(times))
    agent = MCTSAgent(time_budget_ms=2)
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    assert agent.act(state, 0, random.Random(7)) in state.legal_actions()
    assert agent.timed_decisions == 1
    assert agent.timed_iterations == 2
    assert "2 ms" in agent.rationale(state, 0, Action.check())
    assert "coalition selection" in agent.rationale(state, 0, Action.check())

    times = iter((0.0, 1.0))
    monkeypatch.setattr(mcts, "perf_counter", lambda: next(times))
    agent = MCTSAgent(time_budget_ms=0.1)
    assert agent.act(state, 0, random.Random(7)) in state.legal_actions()
    assert agent.timed_iterations == 1
    for value in (0, -1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="positive finite"):
            MCTSAgent(time_budget_ms=value)


def test_mcts_max_n_selection_uses_acting_players_own_utility():
    from poker.agents.mcts import _Node

    actions = (Action.check(), Action.bet(2))
    node = _Node(4)
    node.visits = 2
    left = _Node(4)
    left.visits = 1
    left.total = [3.0, -1.0, -2.0, 0.0]
    right = _Node(4)
    right.visits = 1
    right.total = [-1.0, -3.0, 4.0, 0.0]
    node.children = dict(zip(actions, (left, right)))

    coalition = MCTSAgent(selection_policy="coalition")._select(
        node, acting_player=1, root_player=0, rng=random.Random(1)
    )
    max_n = MCTSAgent(selection_policy="max_n")._select(
        node, acting_player=1, root_player=0, rng=random.Random(1)
    )

    assert coalition == actions[1]
    assert max_n == actions[0]
    with pytest.raises(ValueError, match="Unknown MCTS selection"):
        MCTSAgent(selection_policy="invalid")


def test_heuristic_medium_call_responds_to_pot_odds_only_when_enabled():
    state = SimpleNamespace(pot=4, to_call=1)
    profile = HeuristicProfile()
    baseline = HeuristicAgent()
    candidate = HeuristicAgent(price_sensitive_medium_call=True)

    assert baseline._call_probability(state, 1, profile) == pytest.approx(0.40)
    assert candidate._call_probability(state, 1, profile) == pytest.approx(0.70)
    assert candidate._call_probability(
        SimpleNamespace(pot=2, to_call=1), 1, profile
    ) == pytest.approx(0.40)
    assert candidate._call_probability(
        SimpleNamespace(pot=1.5, to_call=1), 1, profile
    ) == pytest.approx(0.10)
    assert candidate._call_probability(state, 0, profile) == profile.call[0]
    assert candidate._call_probability(
        SimpleNamespace(pot=4, to_call=0), 1, profile
    ) == profile.call[1]


def test_heuristic_late_position_medium_raise_is_preflop_only():
    rules = SimpleNamespace(
        showdown="five_of_seven",
        num_players=4,
        first_actor=lambda round_index, button: (button + 2) % 4,
    )
    state = SimpleNamespace(
        rules=rules, round_index=0, deal=SimpleNamespace(button=0)
    )
    profile = HeuristicProfile()
    baseline = HeuristicAgent()
    candidate = HeuristicAgent(late_position_medium_raise=True)

    assert baseline._raise_probability(state, 0, 1, False, profile) == pytest.approx(0.45)
    assert candidate._raise_probability(state, 2, 1, False, profile) == pytest.approx(0.45)
    assert candidate._raise_probability(state, 0, 1, False, profile) == pytest.approx(0.65)
    assert candidate._raise_probability(state, 0, 0, False, profile) == profile.aggression[0]
    assert candidate._raise_probability(state, 0, 1, True, profile) == profile.raise_pair
    postflop = SimpleNamespace(
        rules=rules, round_index=1, deal=SimpleNamespace(button=0)
    )
    assert candidate._raise_probability(
        postflop, 0, 1, False, profile
    ) == pytest.approx(0.45)


def test_board_pair_override_changes_only_board_only_one_pair():
    private = (
        Card(3, Suit.SPADES), Card(4, Suit.SPADES),
        Card(14, Suit.SPADES), Card(13, Suit.HEARTS),
        Card(5, Suit.SPADES), Card(6, Suit.SPADES),
        Card(8, Suit.SPADES), Card(9, Suit.SPADES),
    )
    board = (
        Card(7, Suit.SPADES), Card(7, Suit.HEARTS), Card(2, Suit.CLUBS),
        Card(14, Suit.DIAMONDS), Card(10, Suit.CLUBS),
    )
    deal = Deal(private, board, cards_per_player=2, num_players=4, button=0)
    state = HOLDEM.state_from_deal(deal)
    candidate = HeuristicAgent(board_pair_medium_raise=True)
    baseline = HeuristicAgent()
    for _ in range(4):
        state = state.apply(_by_kind(state, "call", "check"))
    assert state.current_player() == 1
    assert candidate.hand_strength(state, 1) == (0.45, True)
    assert baseline.act(state, 1, random.Random(0)).kind is ActionKind.BET
    assert candidate.act(state, 1, random.Random(0)).kind is ActionKind.CHECK

    for _ in range(4):
        state = state.apply(_by_kind(state, "check"))
    strength, is_pair = candidate.hand_strength(state, 1)
    assert strength == 0.60
    assert candidate._raise_probability(
        state, 1, candidate._bucket(strength), is_pair, candidate.profile
    ) == candidate.profile.raise_pair

    own_pair_deal = Deal(
        private,
        (Card(3, Suit.HEARTS), *board[1:]),
        cards_per_player=2, num_players=4, button=0,
    )
    own_pair = HOLDEM.state_from_deal(own_pair_deal)
    for _ in range(4):
        own_pair = own_pair.apply(_by_kind(own_pair, "call", "check"))
    assert candidate.hand_strength(own_pair, 0) == (0.45, True)
    assert candidate._raise_probability(own_pair, 0, 1, True, candidate.profile) == 1.0

    before_flop = HOLDEM.state_from_deal(deal)
    assert candidate._raise_probability(before_flop, 1, 1, True, candidate.profile) == 1.0
    with pytest.raises(ValueError, match="must be a boolean"):
        HeuristicAgent(board_pair_medium_raise=1)


def test_heuristic_call_equity_filter_folds_below_pot_odds(monkeypatch):
    from poker.agents import heuristic

    preflop = HOLDEM.initial_state(random.Random(1), button=0)
    preflop_player = preflop.current_player()
    assert preflop.to_call > 0
    profile = HeuristicProfile(
        aggression=(0.0, 0.0, 0.0),
        call=(1.0, 1.0, 1.0),
        raise_pair=0.0,
    )
    baseline = HeuristicAgent(profile=profile)
    candidate = HeuristicAgent(profile=profile, call_equity_samples=60)
    observed = []

    def estimate(state, player, samples: int, seed: int) -> float:
        observed.append((samples, seed))
        return 0.0

    monkeypatch.setattr(heuristic, "estimate_equity", estimate)
    assert baseline.act(preflop, preflop_player, random.Random(7)).kind is ActionKind.CALL
    assert candidate.act(preflop, preflop_player, random.Random(7)).kind is ActionKind.CALL
    assert not observed

    state = preflop
    for _ in range(4):
        state = state.apply(_by_kind(state, "call", "check"))
    assert state.round_index == 1
    state = state.apply(_by_kind(state, "bet"))
    player = state.current_player()
    assert state.to_call > 0
    assert baseline.act(state, player, random.Random(7)).kind is ActionKind.CALL
    assert candidate.act(state, player, random.Random(7)).kind is ActionKind.FOLD
    assert len(observed) == 1
    assert observed[0][0] == 60
    assert isinstance(observed[0][1], int)
    with pytest.raises(ValueError, match="non-negative integer"):
        HeuristicAgent(call_equity_samples=-1)
    with pytest.raises(ValueError, match="must be a boolean"):
        HeuristicAgent(price_sensitive_medium_call=1)
    with pytest.raises(ValueError, match="must be a boolean"):
        HeuristicAgent(late_position_medium_raise=1)


def test_heuristic_raises_with_strong_hand_more_often():
    """Guclu elle (K) saldirganlik, zayif elle (J) gore daha yuksek olmali."""
    agent = HeuristicAgent(profile=HeuristicProfile(aggression=(0.0, 0.5, 1.0), call=(1, 1, 1)))
    strong_bets = 0
    weak_bets = 0
    trials = 40
    for seed in range(trials):
        rng = random.Random(seed)
        strong = KUHN.state_from_deal(kuhn_deal(13, 11))
        weak = KUHN.state_from_deal(kuhn_deal(11, 13))
        if agent.act(strong, 0, rng).kind is ActionKind.BET:
            strong_bets += 1
        if agent.act(weak, 0, rng).kind is ActionKind.BET:
            weak_bets += 1
    assert strong_bets > weak_bets


def test_heuristic_profiles_make_distinct_decisions():
    state = KUHN.state_from_deal(kuhn_deal(12, 11))
    tight = TightPassiveAgent()
    loose = LooseAggressiveAgent()
    tight_bets = sum(
        tight.act(state, 0, random.Random(seed)).kind is ActionKind.BET
        for seed in range(100)
    )
    loose_bets = sum(
        loose.act(state, 0, random.Random(seed)).kind is ActionKind.BET
        for seed in range(100)
    )
    assert loose_bets > tight_bets + 40


def test_epsilon_nash_is_uniform_mixture_over_cfr_policy():
    cfr = CFRAgent(iterations=300, seed=3, game=KUHN)
    cfr.train()
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    baseline = cfr.policy(state, 0)
    exact = EpsilonNashAgent(cfr=cfr, epsilon=0.0)
    noisy = EpsilonNashAgent(cfr=cfr, epsilon=0.2)

    assert exact.policy(state, 0) == baseline
    assert sum(noisy.policy(state, 0).values()) == pytest.approx(1.0)
    assert profile_exploitability(KUHN, exact.policy) >= 0.0
    assert profile_exploitability(KUHN, noisy.policy) >= 0.0


def test_epsilon_nash_rejects_invalid_mixture_rate():
    with pytest.raises(ValueError):
        EpsilonNashAgent(cfr=CFRAgent(game=KUHN), epsilon=1.1)


def test_opponent_model_changes_profile_from_observed_tendencies():
    agent = OpponentModelAgent()
    agent.set_opponent("folding")
    base = agent._modeled_profile()[0]
    for _ in range(10):
        agent.observe_opponent_action(Action.fold(), "folding")
    after_folds = agent._modeled_profile()[0]
    assert after_folds.aggression[1] > base.aggression[1]

    agent.set_opponent("aggressive")
    for _ in range(10):
        agent.observe_opponent_action(Action.bet(1), "aggressive")
    after_bets = agent._modeled_profile()[0]
    assert after_bets.call[1] > agent.profile.call[1]


def test_bandit_learns_separately_for_each_opponent():
    agent = BanditAgent(exploration=0.0)
    agent.set_opponent("weak")
    state = KUHN.state_from_deal(kuhn_deal(12, 11))

    for seed in range(3):
        agent.act(state, 0, random.Random(seed))
        reward = 5.0 if agent._selected == "loose_aggressive" else -5.0
        agent.observe_result(reward)

    agent.act(state, 0, random.Random(4))
    assert agent._selected == "loose_aggressive"
    agent.observe_result(5.0)
    agent.set_opponent("strong")
    agent.act(state, 0, random.Random(5))
    agent.observe_result(-1.0)
    assert "weak" in agent.learning_summary()
    assert "strong" in agent.learning_summary()
    assert sum(arm["hands"] for arm in agent.learning_summary()["weak"].values()) == 4
    assert sum(arm["hands"] for arm in agent.learning_summary()["strong"].values()) == 1


def test_ismcts_returns_legal_reproducible_action():
    state = KUHN.state_from_deal(kuhn_deal(12, 11))
    agent = InformationSetMCTSAgent(iterations=30)
    first = agent.act(state, 0, random.Random(5))
    second = agent.act(state, 0, random.Random(5))
    assert first in state.legal_actions()
    assert second == first


def test_ismcts_can_be_benchmarked_against_mcts_and_cfr():
    ismcts = InformationSetMCTSAgent(iterations=30)
    against_mcts = play_match(
        KUHN, ismcts, MCTSAgent(iterations=30), hands=40, seed=18
    )
    cfr = CFRAgent(iterations=200, game=KUHN)
    cfr.train()
    against_cfr = play_match(KUHN, ismcts, cfr, hands=40, seed=19)
    for report in (against_mcts, against_cfr):
        assert report.hands == 40
        assert report.ev["a"] + report.ev["b"] == pytest.approx(0.0)


def test_opponent_model_uses_observations_in_play_match():
    model = OpponentModelAgent()
    report = play_match(KUHN, model, RandomAgent(), hands=20, seed=13)
    assert report.hands == 20
    assert model.observations["seat:1"]


def test_bandit_learns_from_hand_results_in_play_match():
    bandit = BanditAgent()
    report = play_match(KUHN, bandit, RandomAgent(), hands=12, seed=13)
    assert report.hands == 12
    stats = bandit.learning_summary()["random"]
    assert sum(arm["hands"] for arm in stats.values()) == 12


def test_minimax_value_is_consistent_with_its_choice():
    """Minimax'in sectigi hamle, yasal hamleler icindeki en iyi deger olmali."""
    agent = MinimaxAgent()
    state = LEDUC.state_from_deal(LEDUC.enumerate_deals()[5])
    player = state.current_player()
    chosen = agent.act(state, player, random.Random(3))
    values = {
        action: agent._value(state.apply(action), player, float("-inf"), float("inf"))
        for action in state.legal_actions()
    }
    assert values[chosen] == max(values.values())


def test_cfr_reproduces_known_kuhn_game_value():
    """Kuhn oyun degeri -1/18'dir; CFR profili buna yakinsamalidir (test oracle)."""
    agent = CFRAgent(iterations=2000, seed=3, game=KUHN)
    agent.train()
    value, _ = profile_value(KUHN, agent.policy)
    assert value == pytest.approx(KUHN_GAME_VALUE, abs=0.01)


def test_cfr_policy_is_a_distribution():
    agent = CFRAgent(iterations=300, seed=1, game=KUHN)
    agent.train()
    state = KUHN.state_from_deal(kuhn_deal(13, 11))
    policy = agent.policy(state, 0)
    assert set(policy) == set(state.legal_actions())
    assert sum(policy.values()) == pytest.approx(1.0)


def test_cfr_beats_random_agent_significantly():
    cfr = CFRAgent(iterations=2000, seed=3, game=KUHN)
    cfr.train()
    report = play_match(KUHN, cfr, RandomAgent(), hands=400, seed=99)
    assert report.ev_per_hand["a"] > 0.02
    low, high = report.confidence()["a"]
    assert low > 0.0


def test_minimax_beats_random_agent_on_kuhn():
    report = play_match(KUHN, MinimaxAgent(), RandomAgent(), hands=200, seed=5)
    assert report.ev_per_hand["a"] > 0.0


def test_match_is_zero_sum_overall():
    report = play_match(KUHN, RandomAgent(), HeuristicAgent(), hands=100, seed=7)
    assert report.ev["a"] + report.ev["b"] == pytest.approx(0.0)


def test_seat_swapping_keeps_totals_balanced():
    """Koltuklar degisirken de toplam net sifir olmali."""
    report = play_match(LEDUC, RandomAgent(), HeuristicAgent(), hands=40, seed=4, swap_seats=True)
    assert report.ev["a"] + report.ev["b"] == pytest.approx(0.0)
    assert report.wins["a"] + report.losses["a"] + report.pushes["a"] == 40

# --- Texas Hold'em ajan testleri ----------------------------------------
def _by_kind(state, *kinds):
    """Yasal aksiyonlardan istenen turde olani dondurur."""
    from poker.core.actions import ActionKind

    wanted = {ActionKind[kind.upper()] for kind in kinds}
    for action in state.legal_actions():
        if action.kind in wanted:
            return action
    raise AssertionError(f"yasal aksiyon yok: {kinds}")


def _holdem_four_player_deal(private, public):
    from poker.core.cards import standard_deck
    from poker.core.engine import Deal

    used = set(private + public)
    remaining = [card for card in standard_deck() if card not in used]
    return Deal(
        private=(*private, *remaining[:4]),
        public=public,
        cards_per_player=2,
        num_players=4,
    )


def test_holdem_agents_always_return_legal_actions():
    """Hold'em'de (52 kart, 4 sokak) tum ajanlar yasal aksiyon dondurmeli."""
    from poker.core.games import HOLDEM

    rng = random.Random(21)
    for key in (
        "random",
        "heuristic",
        "tight_passive",
        "loose_aggressive",
        "opponent_model",
        "bandit",
        "contextual_bandit",
        "equity",
        "mcts",
        "ismcts",
    ):
        agent = create_agent(key, "holdem")
        if isinstance(agent, InformationSetMCTSAgent):
            agent.iterations = 12
        for seed in range(3):
            state = HOLDEM.initial_state(random.Random(seed))
            while not state.is_terminal:
                player = state.current_player()
                action = agent.act(state, player, rng)
                assert action in state.legal_actions(), (key, action)
                state = state.apply(state.legal_actions()[0])


def test_mcts_heuristic_rollout_uses_current_players_and_is_reproducible(monkeypatch):
    from poker.core.games import HOLDEM

    calls = []
    original_act = HeuristicAgent.act

    def observe(self, state, player, rng):
        assert player == state.current_player()
        action = original_act(self, state, player, rng)
        assert action in state.legal_actions()
        calls.append(player)
        return action

    monkeypatch.setattr(HeuristicAgent, "act", observe)
    state = HOLDEM.initial_state(random.Random(17), button=0)
    agent = MCTSAgent(iterations=6, rollout_policy="heuristic")
    first = agent._rollout(state, random.Random(12))
    first_calls = calls[:]
    calls.clear()
    assert agent._rollout(state, random.Random(12)) == first
    assert calls == first_calls
    assert len(set(calls)) >= 2
    assert len(first) == 4
    assert sum(first) == pytest.approx(0.0)
    assert "heuristic rollouts" in agent.rationale(state, 2, state.legal_actions()[0])
    calls.clear()
    MCTSAgent(iterations=6)._rollout(state, random.Random(12))
    assert calls == []
    with pytest.raises(ValueError, match="rollout policy"):
        MCTSAgent(rollout_policy="invalid")


def test_equity_agent_raises_with_monster_hand_without_bet():
    """Flop'ta ilk konusan (BB) uclu as ile bahis acmali."""
    from poker.core.actions import ActionKind
    from poker.core.cards import Card, Suit
    from poker.core.games import HOLDEM

    deal = _holdem_four_player_deal(
        private=(
            Card(3, Suit.CLUBS),
            Card(4, Suit.DIAMONDS),
            Card(14, Suit.SPADES),
            Card(14, Suit.HEARTS),
        ),
        public=(
            Card(14, Suit.DIAMONDS),
            Card(7, Suit.CLUBS),
            Card(2, Suit.SPADES),
            Card(9, Suit.HEARTS),
            Card(5, Suit.DIAMONDS),
        ),
    )
    agent = create_agent("equity", "holdem")
    state = HOLDEM.state_from_deal(deal)
    for _ in range(4):
        state = state.apply(_by_kind(state, "call", "check"))
    assert state.round_index == 1
    player = state.current_player()
    assert player == 1  # BB postflop ilk konusur, elinde uclu as var
    action = agent.act(state, player, random.Random(1))
    assert action.kind in (ActionKind.BET, ActionKind.RAISE)


def test_equity_agent_folds_when_equity_is_far_below_pot_odds():
    """River'da umutsuz elde (dort as board'da, kicker dusuk) cekilmeli.

    Board A A A A 2, oyuncunun eli 3-4 => kicker 4. Rakibin 4'ten buyuk
    herhangi bir karti kazanir; kazanma sansi ~%4. Pot odds ~%33.
    """
    from poker.core.actions import ActionKind
    from poker.core.cards import Card, Suit
    from poker.core.games import HOLDEM
    from poker.core.equity import estimate_equity

    deal = _holdem_four_player_deal(
        private=(
            Card(3, Suit.CLUBS),
            Card(4, Suit.DIAMONDS),
            Card(13, Suit.SPADES),
            Card(6, Suit.HEARTS),
        ),
        public=(
            Card(14, Suit.SPADES),
            Card(14, Suit.HEARTS),
            Card(14, Suit.DIAMONDS),
            Card(14, Suit.CLUBS),
            Card(2, Suit.SPADES),
        ),
    )
    state = HOLDEM.state_from_deal(deal)
    for _ in range(4):
        state = state.apply(_by_kind(state, "call", "check"))
    for _ in range(2):  # flop ve turn bahis turlari
        for _ in range(4):
            state = state.apply(_by_kind(state, "check"))
    state = state.apply(_by_kind(state, "bet"))
    state = state.apply(_by_kind(state, "fold"))
    state = state.apply(_by_kind(state, "fold"))
    assert state.current_player() == 0
    assert state.to_call == 4

    equity = estimate_equity(state, 0, samples=300, seed=1)
    pot_odds = state.to_call / (state.pot + state.to_call)
    assert equity < pot_odds - 0.1  # on kosul: matematiksel olarak kayipli

    agent = create_agent("equity", "holdem")
    action = agent.act(state, 0, random.Random(5))
    assert action.kind is ActionKind.FOLD


def test_equity_agent_works_on_kuhn_and_leduc():
    from poker.core.games import KUHN, LEDUC

    for game in (KUHN, LEDUC):
        agent = create_agent("equity", game.rules.name)
        state = game.initial_state(random.Random(4))
        action = agent.act(state, 0, random.Random(2))
        assert action in state.legal_actions()
        assert agent.rationale(state, 0, action)

# --- MCTS gercekten arama yapiyor mu? (regresyon) -------------------------
def test_mcts_beats_random_agent_significantly():
    """Eski hata: MCTS hep ilk yasal aksiyonu oynuyor ve rastgeleye kaybediyordu.

    Yalnizca "yasal aksiyon dondurur mu?" testi bu hatayi yakalayamazdi; bu test
    **davranissal** bir oracle kullanir.
    """
    from poker.agents.random_agent import RandomAgent

    mcts = MCTSAgent(iterations=120)
    report = play_match(KUHN, mcts, RandomAgent(), hands=400, seed=3)
    assert report.ev_per_hand["a"] > 0.10
    assert report.confidence()["a"][0] > 0.0


def test_mcts_exploration_constant_changes_behaviour():
    """Eski hata: exploration degisse de sonuc birebir ayniydi (knob olu)."""
    from poker.agents.random_agent import RandomAgent

    results = set()
    for exploration in (0.2, 2.5):
        mcts = MCTSAgent(iterations=120, exploration=exploration)
        report = play_match(KUHN, mcts, RandomAgent(), hands=200, seed=3)
        results.add(round(report.ev_per_hand["a"], 6))
    assert len(results) == 2


def test_mcts_prefers_folding_a_hopeless_hand_to_a_big_bet():
    """K'ya karsi J ile bahis karsisinda Kuhn'da cekilmek dogrudur."""
    from poker.core.actions import ActionKind

    state = KUHN.state_from_deal(kuhn_deal(13, 11)).apply(Action.bet(1))
    mcts = MCTSAgent(iterations=300)
    folds = sum(
        mcts.act(state, 1, random.Random(seed)).kind is ActionKind.FOLD for seed in range(10)
    )
    assert folds >= 7
