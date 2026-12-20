"""The questions from the brief: who is served first, in each state the elevator can be in?"""
from conftest import boarded, row


def test_car_at_ground_serves_5th_floor_first_then_3rd_on_the_way_down(run):
    result = run("brief-car-at-ground")
    assert boarded(result) == ["A", "B"]
    assert row(result, "A")["boarded"] == 5        # 5 floors up
    assert row(result, "B")["boarded"] == 8        # picked up on the way down, not on the way up
    assert row(result, "A")["alighted"] == row(result, "B")["alighted"] == 12   # shared ride to Ground
    assert result.metrics["floors_moved"] == 10 and result.metrics["reversals"] == 1


def test_car_moving_up_does_not_stop_for_B_on_the_way_up(run):
    result = run("brief-car-moving-up")
    assert boarded(result) == ["A", "B"]
    frames_at_3_going_up = [frame for frame in result.frames if frame["floor"] == 3 and frame["dir"] == "up"]
    assert all(frame["action"] != "dwell" for frame in frames_at_3_going_up)


def test_empty_car_moving_down_reverses_for_A_because_it_is_one_floor_away(run):
    result = run("brief-car-moving-down")
    assert boarded(result) == ["A", "B"]
    assert row(result, "A")["wait"] == 1
    assert result.metrics["floors_moved"] == 6      # 4->5, 5->0 and a 1-floor detour... vs 14 for plain LOOK


def test_plain_look_does_not_reverse_and_pays_for_it(run):
    adaptive = run("brief-car-moving-down", "adaptive")
    look = run("brief-car-moving-down", "look")
    assert boarded(look) == ["B", "A"]
    assert adaptive.metrics["avg_wait"] < look.metrics["avg_wait"]
    assert adaptive.metrics["floors_moved"] < look.metrics["floors_moved"]


def test_loaded_car_moving_down_serves_B_on_3_first_and_does_not_reverse_for_A(run):
    """Same position as the empty-car case, but rider C is aboard heading to Ground, so the car may not
    turn back up to the 5th floor: that would carry C away from their destination."""
    result = run("brief-car-moving-down-loaded")
    frames = {frame["t"]: frame for frame in result.frames}
    # at t=2, when A and B press, the car is on floor 4, heading down, with C aboard
    assert (frames[2]["floor"], frames[2]["dir"], frames[2]["onboard"]) == (4, "down", ["C"])
    assert boarded(result) == ["C", "B", "A"]
    assert row(result, "B")["boarded"] == 3 and row(result, "B")["alighted"] == row(result, "C")["alighted"] == 7   # B shares C's ride
    assert row(result, "A")["boarded"] > row(result, "C")["alighted"]       # A is collected on a later trip
    assert result.metrics["wrong_way_rides"] == 0


def test_the_loaded_and_empty_cases_differ_only_by_who_is_aboard(run):
    """Empty car on 4 going down reverses for A; the same car with C aboard must not."""
    empty = run("brief-car-moving-down")
    loaded = run("brief-car-moving-down-loaded")
    assert boarded(empty) == ["A", "B"]
    assert boarded(loaded)[1:] == ["B", "A"]


def test_direction_blind_nearest_first_carries_the_loaded_rider_away_from_Ground(run):
    result = run("brief-car-moving-down-loaded", "sstf")
    assert result.metrics["wrong_way_rides"] > 0 and run("brief-car-moving-down-loaded").metrics["wrong_way_rides"] == 0


def test_car_already_at_5th_takes_A_immediately_then_B(run):
    result = run("brief-car-at-fifth")
    assert boarded(result) == ["A", "B"]
    assert row(result, "A")["wait"] == 0 and result.metrics["reversals"] == 0


def test_car_parked_at_3rd_still_serves_5th_first_by_default(run):
    """B is on the car's own floor but the car is heading up: B waits for the return leg."""
    result = run("brief-car-at-third")
    assert boarded(result) == ["A", "B"]


def test_direction_blind_strategies_would_carry_B_the_wrong_way(run):
    result = run("brief-car-at-ground", "sstf")
    assert boarded(result) == ["B", "A"]
    rider_b = row(result, "B")
    assert rider_b["ride"] > 3                       # B rides up to 5 and back instead of straight to Ground


def test_simultaneous_requests_are_planned_together(run):
    result = run("eight-people-simultaneous")
    assert result.metrics["passengers"] == 8
    assert all(passenger_row["boarded"] >= passenger_row["requested"] for passenger_row in result.passengers)


def test_decision_trace_shows_the_alternatives_that_were_priced(run):
    result = run("brief-car-moving-down")
    first = result.decisions[0]
    assert first["chosen"] == "look-up-first"
    assert set(first["costs"]) == {"look", "look-up-first", "look-down-first"}
    assert first["costs"]["look-up-first"] < first["costs"]["look"]


def test_wrong_way_rides_are_counted_and_only_sstf_has_them(run):
    """sstf carries B up before down (2 rider-ticks); every direction-respecting strategy has none."""
    assert run("brief-car-at-ground", "sstf").metrics["wrong_way_rides"] == 2
    for strategy in ("adaptive", "look", "fcfs"):
        assert run("brief-car-at-ground", strategy).metrics["wrong_way_rides"] == 0


def test_wrong_way_metric_matches_the_recorded_frames(run):
    """Independent check: recount from the frame-by-frame record."""
    from elevator import SCENARIOS
    scenario = SCENARIOS["eight-people-simultaneous"]
    result = run(scenario, "sstf")
    destinations = {passenger.id: passenger.destination for passenger in scenario.passengers}
    recount = sum(
        1 for before, after in zip(result.frames, result.frames[1:])
        for passenger_id in set(before["onboard"]) & set(after["onboard"])
        if abs(after["floor"] - destinations[passenger_id]) > abs(before["floor"] - destinations[passenger_id]))
    assert recount == result.metrics["wrong_way_rides"] == 10
