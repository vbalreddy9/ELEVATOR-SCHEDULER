import pytest

from elevator.server import ApiError, api_catalog, api_compare, api_run


def test_catalog_lists_scenarios_and_strategies():
    catalog = api_catalog()
    assert "brief-car-at-ground" in {scenario["name"] for scenario in catalog["scenarios"]}
    assert {"adaptive", "look", "sstf", "fcfs"} <= set(catalog["strategies"])


def test_run_returns_frames_events_metrics_and_decisions():
    run = api_run("brief-car-at-ground", "adaptive")
    assert run["metrics"]["passengers"] == 2 and run["frames"][0]["action"] == "start"
    assert run["events"] and run["decisions"]


def test_compare_covers_every_strategy():
    assert set(api_compare("brief-car-at-ground")["metrics"]) >= {"adaptive", "look", "sstf", "fcfs"}


def test_custom_scenario_goes_through_the_validator():
    valid_scenario = {"passengers": [{"id": "X", "origin": 4, "dest": 1, "t": 0}], "start_floor": 2}
    assert api_run(None, "adaptive", valid_scenario)["metrics"]["passengers"] == 1
    with pytest.raises(ApiError):
        api_run(None, "adaptive", {"passengers": [{"id": "X", "origin": 4, "dest": 99, "t": 0}]})


@pytest.mark.parametrize("scenario,strategy,status", [("nope", "adaptive", 404), ("brief-car-at-ground", "nope", 404)])
def test_unknown_names_are_404(scenario, strategy, status):
    with pytest.raises(ApiError) as error:
        api_run(scenario, strategy)
    assert error.value.status == status
