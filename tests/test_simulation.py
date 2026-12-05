"""Adaptif simulasyon modu testleri.

Bu dosya, simulasyonun **iddia ettigi davranisi** dogrular:

* Adaptif modda parametreler gercekten degisir, sinirlar icinde kalir ve
  iz kaydi tutulur.
* Her eslesme sifir toplamdir (para korunumu).
* Ayarlanabilir parametresi olmayan ajanlar (minimax, CFR) adapte olamaz;
  bu durum raporda acikca belirtilir.
"""

from __future__ import annotations

import pytest

from poker.agents.tuning import Knob, Tuner, bind_tuner, is_tunable_key
from poker.match.simulation import MODES, run_simulation

FOUR = ["heuristic", "equity", "random", "mcts"]


# --- Tuner birim testleri ---------------------------------------------
def test_knob_rejects_out_of_range_start_and_bad_step():
    with pytest.raises(ValueError):
        Knob("x", 5.0, 0.0, 1.0, 0.1)
    with pytest.raises(ValueError):
        Knob("x", 0.5, 1.0, 0.0, 0.1)
    with pytest.raises(ValueError):
        Knob("x", 0.5, 0.0, 1.0, 0.0)


def test_tuner_requires_at_least_one_knob():
    with pytest.raises(ValueError):
        Tuner({}, lambda values: None)


def test_tuner_requires_valid_window_and_decay():
    knob = {"x": Knob("x", 0.5, 0.0, 1.0, 0.1)}
    with pytest.raises(ValueError):
        Tuner(knob, lambda values: None, window=0)
    with pytest.raises(ValueError):
        Tuner(knob, lambda values: None, decay=1.0)


def test_tuner_does_not_adapt_before_window_fills():
    tuned: list[dict] = []
    tuner = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, tuned.append, window=4)

    for _ in range(3):
        assert tuner.observe(1.0) == []
    assert tuner.snapshot() == {"x": 0.5}
    assert tuned == []

    changes = tuner.observe(1.0)
    assert changes and changes[0].knob == "x"
    assert tuner.snapshot()["x"] == pytest.approx(0.7)
    assert tuned[-1] == {"x": pytest.approx(0.7)}


def test_tuner_reverses_direction_and_shrinks_step_on_significant_regression():
    # Pencere ici varyans 0 -> standart hata 0 -> her dusus anlamlidir.
    tuner = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, lambda values: None, window=2)

    tuner.observe(1.0)  # ilk pencerede kesif: 0.7
    tuner.observe(1.0)
    assert tuner.snapshot()["x"] == pytest.approx(0.7)

    tuner.observe(-1.0)  # anlamli kotulesme -> yon ters, adim kuculur
    changes = tuner.observe(-1.0)
    assert changes
    assert tuner.snapshot()["x"] < 0.7
    assert "significant decline" in changes[0].reason
    assert tuner.knobs["x"].step < 0.2


def test_tuner_ignores_a_drop_that_is_within_noise():
    """Gurultulu pencerede kucuk dusus yonu cevirmemeli (anlamlilik kapisi)."""
    tuner = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, lambda values: None, window=4, z=1.0)

    for value in (4.0, -4.0, 4.0, -4.0):  # ort 0.0, sd buyuk
        tuner.observe(value)
    assert tuner.snapshot()["x"] == pytest.approx(0.7)  # ilk kesif adimi
    step_before = tuner.knobs["x"].step

    for value in (3.0, -5.0, 3.0, -5.0):  # ort -1.0: dusus 1.0, SE ~ 2.3
        tuner.observe(value)

    assert tuner.knobs["x"].direction == 1.0  # yon degismedi
    assert tuner.knobs["x"].step == step_before  # adim kuculmedi
    assert tuner.snapshot()["x"] == pytest.approx(0.9)


def test_tuner_with_zero_z_behaves_like_plain_hill_climbing():
    tuner = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, lambda values: None, window=4, z=0.0)
    for value in (4.0, -4.0, 4.0, -4.0):
        tuner.observe(value)
    for value in (3.0, -5.0, 3.0, -5.0):
        tuner.observe(value)
    assert tuner.knobs["x"].direction == -1.0  # z=0: her dusus yon cevirir


def test_tuner_rejects_negative_z():
    with pytest.raises(ValueError):
        Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.1)}, lambda values: None, z=-0.1)


def test_tuner_never_leaves_bounds_and_flips_at_the_edge():
    tuner = Tuner({"x": Knob("x", 0.9, 0.0, 1.0, 0.5)}, lambda values: None, window=1)
    for _ in range(12):
        tuner.observe(1.0)
        assert 0.0 <= tuner.snapshot()["x"] <= 1.0
    # Tavana dayandiysa yon cevrilmis olmali, yani bir noktada azalmis olacak.
    assert tuner.snapshot()["x"] < 1.0


def test_tuner_integer_knob_stays_integral():
    tuner = Tuner(
        {"i": Knob("i", 100.0, 40.0, 400.0, 60.0, integer=True)},
        lambda values: None,
        window=1,
    )
    for _ in range(10):
        tuner.observe(1.0)
        assert float(tuner.snapshot()["i"]).is_integer()


def test_tuner_restores_direction_step_and_partial_window():
    first_values = []
    tuner = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, first_values.append, window=2)
    for value in (1, 1, -1, -1, 2):
        tuner.observe(value)
    restored_values = []
    restored = Tuner({"x": Knob("x", 0.5, 0.0, 1.0, 0.2)}, restored_values.append)
    restored.restore_persistence_state(tuner.persistence_state())
    assert restored_values[-1] == first_values[-1]
    assert restored.knobs["x"].direction == -1
    assert restored.knobs["x"].step < 0.2
    assert restored.observe(2) == tuner.observe(2)
    assert restored.persistence_state() == tuner.persistence_state()


def test_is_tunable_key_matches_bindable_agents():
    from poker.agents import create_agent

    for key in (
        "random", "heuristic", "tight_passive", "loose_aggressive",
        "opponent_model", "equity", "mcts", "ismcts",
    ):
        assert is_tunable_key(key)
        assert bind_tuner(create_agent(key, "kuhn")) is not None
    for key in ("minimax", "cfr"):
        assert not is_tunable_key(key)
        assert bind_tuner(create_agent(key, "kuhn")) is None


@pytest.mark.parametrize("key", ["tight_passive", "loose_aggressive", "ismcts"])
def test_new_tunable_agents_change_strategy_after_observations(key):
    from poker.agents import create_agent

    agent = create_agent(key, "holdem")
    tuner = bind_tuner(agent)
    initial = tuner.snapshot()
    for _ in range(tuner.window):
        tuner.observe(1.0)
    assert tuner.snapshot() != initial
    if key == "ismcts":
        assert agent.exploration == tuner.snapshot()["exploration"]
    else:
        assert agent.profile.aggression[1] == pytest.approx(tuner.snapshot()["aggression"])
        assert agent.profile.call[1] == pytest.approx(tuner.snapshot()["tightness"])


def test_adaptive_comparison_updates_all_four_agents():
    from poker.agents.random_agent import RandomAgent
    from poker.core.games import HOLDEM
    from poker.match.runner import play_match

    agents = [RandomAgent() for _ in range(4)]
    play_match(HOLDEM, agents[0], agents[1], hands=8, seed=3,
               extra_agents=(agents[2], agents[3]), adaptive=True)
    assert all(agent.bet_bias == pytest.approx(0.55) for agent in agents)


# --- simulasyon testleri ----------------------------------------------
def test_invalid_mode_is_rejected():
    for mode in ("fixed", "sihirli"):
        with pytest.raises(ValueError):
            run_simulation("kuhn", ["random", "heuristic"], hands_per_pair=4, mode=mode)


def test_agent_count_bounds_are_enforced():
    with pytest.raises(ValueError):
        run_simulation("kuhn", ["random"], hands_per_pair=4)
    with pytest.raises(ValueError):
        run_simulation("kuhn", ["random"] * 7, hands_per_pair=4)


def test_unknown_agent_key_raises():
    with pytest.raises(KeyError):
        run_simulation("kuhn", ["random", "yok-boyle-ajan"], hands_per_pair=4)


def test_adaptive_mode_produces_traces_and_changes_params():
    report = run_simulation("kuhn", FOUR, hands_per_pair=24, mode="adaptive", seed=5)
    data = report.as_dict()

    for row in data["leaderboard"]:
        assert row["adaptations"], f"{row['key']} hic adapte olmadi"
        # Baslangic degerinden farkli bir son degere ulasilmis olmali.
        assert row["params"]

    changes = [change for row in data["leaderboard"] for change in row["adaptations"]]
    assert all({"knob", "old", "new", "hands", "reason"} <= set(c) for c in changes)


def test_every_pairing_is_zero_sum_and_hands_add_up():
    report = run_simulation("leduc", FOUR, hands_per_pair=6, mode="adaptive", seed=11)
    data = report.as_dict()

    assert len(data["pairings"]) == 6  # C(4,2)
    for pairing in data["pairings"]:
        assert pairing["hands"] == 6
        assert pairing["net_a"] + pairing["net_b"] == pytest.approx(0.0)

    assert data["total_hands"] == 6 * 6
    assert data["zero_sum_check"] == pytest.approx(0.0)
    for row in data["leaderboard"]:
        assert row["hands"] == 3 * 6  # her ajan 3 rakiple eslesir
        assert row["wins"] + row["losses"] + row["pushes"] == row["hands"]


def test_leaderboard_is_sorted_by_ev_per_hand():
    report = run_simulation("kuhn", FOUR, hands_per_pair=10, seed=13)
    values = [row["ev_per_hand"] for row in report.as_dict()["leaderboard"]]
    assert values == sorted(values, reverse=True)
    assert [row["rank"] for row in report.as_dict()["leaderboard"]] == [1, 2, 3, 4]


def test_run_is_reproducible_with_same_seed():
    first = run_simulation("kuhn", FOUR, hands_per_pair=8, mode="adaptive", seed=21)
    second = run_simulation("kuhn", FOUR, hands_per_pair=8, mode="adaptive", seed=21)

    first_rows = first.as_dict()["leaderboard"]
    second_rows = second.as_dict()["leaderboard"]
    assert [r["net"] for r in first_rows] == [r["net"] for r in second_rows]
    assert [r["params"] for r in first_rows] == [r["params"] for r in second_rows]


def test_different_seeds_produce_different_results():
    first = run_simulation("kuhn", FOUR, hands_per_pair=8, seed=1)
    second = run_simulation("kuhn", FOUR, hands_per_pair=8, seed=2)
    assert [r["net"] for r in first.as_dict()["leaderboard"]] != [
        r["net"] for r in second.as_dict()["leaderboard"]
    ]


def test_non_tunable_agents_are_reported_honestly():
    report = run_simulation(
        "kuhn", ["minimax", "cfr", "random", "heuristic"], hands_per_pair=6, mode="adaptive", seed=4
    )
    data = report.as_dict()
    rows = {row["key"]: row for row in data["leaderboard"]}

    assert rows["minimax"]["tunable"] is False
    assert rows["cfr"]["tunable"] is False
    assert rows["minimax"]["adaptive"] is False
    assert rows["cfr"]["adaptive"] is False
    assert rows["minimax"]["params"] == {}
    assert rows["random"]["tunable"] is True

    notes = " ".join(data["notes"])
    assert "cannot adapt" in notes


def test_duplicate_agent_keys_get_unique_ids():
    report = run_simulation("kuhn", ["random", "random", "random"], hands_per_pair=4, seed=2)
    ids = [participant.id for participant in report.participants]
    assert len(ids) == len(set(ids)) == 3


def test_notes_explain_round_robin_and_mode():
    adaptive = run_simulation("kuhn", FOUR, hands_per_pair=4, seed=1).as_dict()

    assert any("round-robin" in note for note in adaptive["notes"])
    assert any("Adaptive mode" in note for note in adaptive["notes"])


def test_holdem_simulation_works_with_all_supported_agents():
    report = run_simulation(
        "holdem", ["heuristic", "equity", "random", "mcts"], hands_per_pair=4, mode="adaptive", seed=8
    )
    data = report.as_dict()
    assert data["total_hands"] == 4
    assert data["zero_sum_check"] == pytest.approx(0.0)
    assert len(data["leaderboard"]) == 4
    assert len(data["tables"]) == 1
    assert len(data["tables"][0]["seats"]) == 4
    assert sum(data["tables"][0]["button_hands_per_seat"]) == 4


@pytest.mark.parametrize("keys", [
    ["tight_passive", "opponent_model", "bandit", "contextual_bandit"],
    ["random", "heuristic", "equity", "mcts"],
    ["ismcts", "random", "random", "random"],
])
def test_every_holdem_agent_adapts_in_simulation(keys):
    report = run_simulation("holdem", keys, hands_per_pair=4, adapt_window=2, seed=8)
    for row in report.as_dict()["leaderboard"]:
        assert row["adaptive"]
        assert row["adaptations"] or row["learning"]


def test_online_agents_learn_in_simulation():
    keys = ["opponent_model", "bandit"]
    adaptive = run_simulation("kuhn", keys, hands_per_pair=8, mode="adaptive", seed=17)

    adaptive_rows = {row["key"]: row for row in adaptive.as_dict()["leaderboard"]}
    assert all(row["tunable"] for row in adaptive_rows.values())
    assert adaptive_rows["opponent_model"]["learning"]["seat:1"]
    learned_hands = sum(
        arm["hands"] for arm in adaptive_rows["bandit"]["learning"]["opponent_model"].values()
    )
    assert 0 < learned_hands <= 8


def test_modes_constant_is_exposed():
    assert set(MODES) == {"adaptive"}
