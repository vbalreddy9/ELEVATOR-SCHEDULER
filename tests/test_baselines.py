from elevator import FcfsPolicy, SstfPolicy, SweepPolicy, Passenger, Scenario, simulate
from conftest import boarded


def _scenario(*riders, start=0):
    return Scenario("test", "", tuple(Passenger(*rider) for rider in riders), start_floor=start)


def test_fcfs_never_shares_the_car():
    result = simulate(_scenario(("A", 5, 0, 0), ("B", 3, 0, 0)), FcfsPolicy())
    assert max(len(frame["onboard"]) for frame in result.frames) == 1
    assert boarded(result) == ["A", "B"]


def test_sstf_goes_to_nearest_floor_first():
    result = simulate(_scenario(("A", 5, 0, 0), ("B", 3, 0, 0)), SstfPolicy())
    assert boarded(result) == ["B", "A"]


def test_look_serves_everyone_on_the_way_up_then_sweeps_back_down_once():
    result = simulate(_scenario(("A", 2, 4, 0), ("B", 1, 0, 0), ("C", 3, 5, 0)), SweepPolicy("keep"))
    rows = {row["id"]: row for row in result.passengers}
    assert rows["A"]["alighted"] < rows["B"]["boarded"] and rows["C"]["alighted"] < rows["B"]["boarded"]
    assert result.metrics["floors_moved"] == 10 and result.metrics["reversals"] == 1   # 0->5 once, 5->0 once


def test_sweep_first_up_vs_down_changes_who_is_served_first_when_car_is_empty():
    scenario = _scenario(("A", 5, 4, 0), ("B", 1, 0, 0), start=3)
    assert boarded(simulate(scenario, SweepPolicy("up")))[0] == "A"
    assert boarded(simulate(scenario, SweepPolicy("down")))[0] == "B"


def test_only_riders_heading_the_same_way_board_a_moving_car():
    # car must go up to 4 for X; Y (on floor 2, wants DOWN) must wait for the return trip
    result = simulate(_scenario(("X", 1, 4, 0), ("Y", 2, 0, 0)), SweepPolicy("keep"))
    assert boarded(result) == ["X", "Y"]
    rider_y = next(row for row in result.passengers if row["id"] == "Y")
    rider_x = next(row for row in result.passengers if row["id"] == "X")
    assert rider_y["boarded"] > rider_x["alighted"] - 1
