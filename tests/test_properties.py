"""Invariants that must hold for every strategy on many seeded random scenarios."""
import itertools
import statistics

import pytest

from elevator import STRATEGIES, Scenario, make_policy, random_scenario, simulate

SEEDS = range(40)
PROFILES = ("down-peak", "up-peak", "mixed")


@pytest.mark.parametrize("strategy", sorted(STRATEGIES))
@pytest.mark.parametrize("profile", PROFILES)
def test_everyone_is_served_and_the_timeline_is_physically_consistent(strategy, profile):
    for seed in SEEDS:
        scenario = random_scenario(seed, n=8, profile=profile)
        result = simulate(scenario, make_policy(strategy))
        assert len(result.passengers) == len(scenario.passengers)
        for row in result.passengers:
            assert row["boarded"] >= row["requested"]                     # nobody boards before pressing
            assert row["alighted"] > row["boarded"]                       # rides take time
            assert row["ride"] >= abs(row["dest"] - row["origin"])        # cannot beat one floor per tick
        floors = [frame["floor"] for frame in result.frames]
        assert all(abs(after - before) <= 1 for before, after in zip(floors, floors[1:]))   # one floor per tick
        assert all(scenario.bottom <= floor <= scenario.top for floor in floors)


@pytest.mark.parametrize("strategy", sorted(STRATEGIES))
def test_runs_are_deterministic(strategy):
    scenario = random_scenario(3, n=8, profile="mixed")
    first_run = simulate(scenario, make_policy(strategy))
    second_run = simulate(scenario, make_policy(strategy))
    assert first_run.frames == second_run.frames and first_run.metrics == second_run.metrics


def test_order_of_simultaneous_requests_does_not_matter():
    base = random_scenario(5, n=8, profile="down-peak")
    for ordering in itertools.islice(itertools.permutations(base.passengers), 6):
        reordered = Scenario(base.name, "", tuple(ordering), base.bottom, base.top,
                             base.start_floor, base.start_direction)
        assert simulate(reordered, make_policy("adaptive")).metrics == simulate(base, make_policy("adaptive")).metrics


def test_adaptive_beats_fcfs_and_is_competitive_with_look_on_average():
    def mean(strategy, key):
        values = []
        for profile in PROFILES:
            for seed in range(30):
                values.append(simulate(random_scenario(seed, profile=profile), make_policy(strategy)).metrics[key])
        return statistics.fmean(values)

    assert mean("adaptive", "avg_wait") < mean("fcfs", "avg_wait")
    assert mean("adaptive", "avg_wait") <= mean("look", "avg_wait") + 1e-9


@pytest.mark.parametrize("strategy", ["adaptive", "look", "fcfs"])
def test_direction_respecting_strategies_never_carry_anyone_the_wrong_way(strategy):
    for profile in PROFILES:
        for seed in SEEDS:
            metrics = simulate(random_scenario(seed, n=8, profile=profile), make_policy(strategy)).metrics
            assert metrics["wrong_way_rides"] == 0, f"{strategy} seed {seed} {profile}"


def test_sstf_does_carry_riders_the_wrong_way_somewhere():
    total = sum(simulate(random_scenario(seed, profile="mixed"), make_policy("sstf")).metrics["wrong_way_rides"]
                for seed in SEEDS)
    assert total > 0


def test_direction_rule_no_adaptive_rider_is_carried_away_from_their_destination():
    for seed in SEEDS:
        scenario = random_scenario(seed, n=8, profile="mixed")
        result = simulate(scenario, make_policy("adaptive"))
        routes = {passenger.id: (passenger.origin, passenger.destination) for passenger in scenario.passengers}
        for row in result.passengers:
            origin, destination = routes[row["id"]]
            ride_frames = [frame for frame in result.frames if row["boarded"] < frame["t"] <= row["alighted"]]
            distances = [abs(frame["floor"] - destination) for frame in ride_frames]
            starting_distance = abs(origin - destination)
            assert max(distances, default=0) <= starting_distance, \
                f"seed {seed}: {row['id']} was carried away from floor {destination}"
