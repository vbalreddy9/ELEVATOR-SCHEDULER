import pytest

from elevator import Passenger, Scenario, ScenarioError, parse_scenario, random_scenario


def good(**overrides):
    data = {"passengers": [{"id": "A", "origin": 5, "dest": 0, "t": 0}]}
    data.update(overrides)
    return data


def test_valid_scenario_parses():
    scenario = parse_scenario(good(start_floor=2, start_dir="up", name="x"))
    assert scenario.start_floor == 2 and scenario.passengers[0].call_direction.label == "down"


@pytest.mark.parametrize("bad", [
    [], "text", {"passengers": []}, {"passengers": "A"},
    good(extra=1),
    good(start_dir="sideways"),
    good(start_floor=99),
    good(passengers=[{"id": "A", "origin": 1, "dest": 1, "t": 0}]),        # same floor
    good(passengers=[{"id": "A", "origin": 1, "dest": 9, "t": 0}]),        # outside building
    good(passengers=[{"id": "A", "origin": 1.5, "dest": 2, "t": 0}]),      # float
    good(passengers=[{"id": "A", "origin": True, "dest": 2, "t": 0}]),     # bool is not an int here
    good(passengers=[{"id": "A", "origin": 1, "dest": 2, "t": -1}]),       # negative time
    good(passengers=[{"id": "A", "origin": 1, "dest": 2, "t": 0}] * 2),    # duplicate ids
    good(passengers=[{"id": "A", "origin": 1, "dest": 2, "t": 0, "x": 1}]),
    good(passengers=[{"origin": 1, "dest": 2, "t": 0}]),                    # missing id
    good(passengers=[{"id": "P%d" % index, "origin": 0, "dest": 1, "t": 0} for index in range(201)]),
])
def test_invalid_scenarios_are_rejected(bad):
    with pytest.raises(ScenarioError):
        parse_scenario(bad)


def test_model_invariants():
    with pytest.raises(ValueError):
        Passenger("A", 2, 2, 0)
    with pytest.raises(ValueError):
        Scenario("s", "", (), top=0, bottom=0)


def test_random_scenarios_are_reproducible_and_valid():
    assert random_scenario(7) == random_scenario(7)
    assert random_scenario(7) != random_scenario(8)
    with pytest.raises(ScenarioError):
        random_scenario(1, profile="nope")
