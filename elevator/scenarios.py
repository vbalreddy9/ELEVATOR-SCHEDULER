"""Built-in scenarios, a seeded random generator and a strict scenario parser.

`parse_scenario` is the single gate for untrusted input (API calls today, LLM-generated
scenarios later): anything that does not validate is rejected before it reaches the core.
"""
from __future__ import annotations

import random

from .models import Direction, Passenger, Scenario

MAX_PASSENGERS = 200


class ScenarioError(ValueError):
    """Invalid scenario input."""


# ---------------------------------------------------------------------------- built-ins
def _brief(name: str, description: str, start_floor: int, start_direction: Direction) -> Scenario:
    """The exact case from the brief: A on 5 and B on 3, both pressing DOWN at 5:00 PM."""
    return Scenario(
        name=name, description=description, start_floor=start_floor, start_direction=start_direction,
        passengers=(Passenger("A", 5, 0, 0), Passenger("B", 3, 0, 0)),
    )


def _builtin() -> dict[str, Scenario]:
    scenarios = [
        _brief("brief-car-at-ground", "A(5->G) and B(3->G) press DOWN together; car idle at Ground.", 0, Direction.IDLE),
        _brief("brief-car-moving-up", "Same requests; car is on floor 1 travelling UP.", 1, Direction.UP),
        _brief("brief-car-moving-down", "Same requests; car is on floor 4 travelling DOWN (empty).", 4, Direction.DOWN),
        Scenario(
            name="brief-car-moving-down-loaded",
            description=("Car is travelling DOWN with rider C aboard (picked up on 5, heading to Ground) and is on "
                         "floor 4 when A(5->G) and B(3->G) press DOWN at t=2."),
            start_floor=5,
            passengers=(Passenger("C", 5, 0, 0), Passenger("A", 5, 0, 2), Passenger("B", 3, 0, 2)),
        ),
        _brief("brief-car-at-third", "Same requests; car idle on the 3rd floor, right where B is.", 3, Direction.IDLE),
        _brief("brief-car-at-fifth", "Same requests; car idle on the 5th floor, right where A is.", 5, Direction.IDLE),
        Scenario(
            name="eight-people-peak",
            description="Eight people at the 5 PM rush: mostly heading to Ground, two others heading elsewhere.",
            start_floor=2,
            passengers=(
                Passenger("P1", 5, 0, 0), Passenger("P2", 3, 0, 0), Passenger("P3", 4, 0, 2),
                Passenger("P4", 2, 0, 3), Passenger("P5", 0, 3, 4), Passenger("P6", 1, 0, 5),
                Passenger("P7", 5, 2, 6), Passenger("P8", 3, 0, 10),
            ),
        ),
        Scenario(
            name="eight-people-simultaneous",
            description="Eight people all press their buttons on the same tick (worst-case simultaneity).",
            start_floor=0,
            passengers=(
                Passenger("P1", 5, 0, 0), Passenger("P2", 4, 0, 0), Passenger("P3", 3, 0, 0),
                Passenger("P4", 2, 0, 0), Passenger("P5", 1, 0, 0), Passenger("P6", 0, 5, 0),
                Passenger("P7", 0, 3, 0), Passenger("P8", 2, 4, 0),
            ),
        ),
    ]
    return {scenario.name: scenario for scenario in scenarios}


SCENARIOS: dict[str, Scenario] = _builtin()


# ---------------------------------------------------------------------------- generator
def random_scenario(seed: int, n: int = 8, profile: str = "down-peak", window: int = 30,
                    top: int = 5) -> Scenario:
    """Seeded random traffic. profile: down-peak (5 PM), up-peak (9 AM) or mixed."""
    if profile not in ("down-peak", "up-peak", "mixed"):
        raise ScenarioError(f"unknown profile {profile!r}")
    rng = random.Random(seed)
    riders = []
    for index in range(n):
        request_tick = rng.randint(0, window)
        if profile == "down-peak" and rng.random() < 0.8:
            origin = rng.randint(1, top)
            destination = 0
        elif profile == "up-peak" and rng.random() < 0.8:
            origin = 0
            destination = rng.randint(1, top)
        else:
            origin = rng.randint(0, top)
            destination = rng.choice([floor for floor in range(top + 1) if floor != origin])
        riders.append(Passenger(f"P{index + 1}", origin, destination, request_tick))
    return Scenario(name=f"random-{profile}-{seed}", description=f"{n} random riders ({profile}, seed {seed})",
                    passengers=tuple(riders), start_floor=rng.randint(0, top), top=top)


# ---------------------------------------------------------------------------- parser
def _integer(value, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ScenarioError(f"{field_name} must be an integer, got {value!r}")
    return value


def parse_scenario(data) -> Scenario:
    """Validate untrusted JSON-like data and build a Scenario, or raise ScenarioError."""
    if not isinstance(data, dict):
        raise ScenarioError("scenario must be an object")
    unknown = set(data) - {"name", "description", "bottom", "top", "start_floor", "start_dir", "passengers"}
    if unknown:
        raise ScenarioError(f"unknown field(s): {sorted(unknown)}")
    raw_passengers = data.get("passengers")
    if not isinstance(raw_passengers, list) or not raw_passengers:
        raise ScenarioError("passengers must be a non-empty list")
    if len(raw_passengers) > MAX_PASSENGERS:
        raise ScenarioError(f"at most {MAX_PASSENGERS} passengers are allowed")
    passengers = []
    for index, item in enumerate(raw_passengers):
        if not isinstance(item, dict) or set(item) - {"id", "origin", "dest", "t"} or "id" not in item:
            raise ScenarioError(f"passengers[{index}] must have exactly: id, origin, dest, t")
        passenger_id = item["id"]
        if not isinstance(passenger_id, str) or not passenger_id or len(passenger_id) > 32:
            raise ScenarioError(f"passengers[{index}].id must be a short non-empty string")
        try:
            passengers.append(Passenger(passenger_id,
                                        _integer(item.get("origin"), f"passengers[{index}].origin"),
                                        _integer(item.get("dest"), f"passengers[{index}].dest"),
                                        _integer(item.get("t", 0), f"passengers[{index}].t")))
        except ValueError as error:
            raise ScenarioError(str(error)) from None
    direction_name = data.get("start_dir", "idle")
    if direction_name not in ("up", "down", "idle"):
        raise ScenarioError("start_dir must be 'up', 'down' or 'idle'")
    name = data.get("name", "custom")
    description = data.get("description", "")
    if not isinstance(name, str) or not isinstance(description, str):
        raise ScenarioError("name and description must be strings")
    try:
        return Scenario(
            name=name[:80], description=description[:300], passengers=tuple(passengers),
            bottom=_integer(data.get("bottom", 0), "bottom"), top=_integer(data.get("top", 5), "top"),
            start_floor=_integer(data.get("start_floor", 0), "start_floor"),
            start_direction=Direction[direction_name.upper()],
        )
    except ValueError as error:
        raise ScenarioError(str(error)) from None
