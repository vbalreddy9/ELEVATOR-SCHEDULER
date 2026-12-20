"""Run a scenario under a policy and record everything the UI and the tests need."""
from __future__ import annotations

from dataclasses import dataclass, field

from .metrics import compute_metrics, passenger_rows
from .models import Scenario
from .policies import Policy
from .world import World


class SimulationError(RuntimeError):
    """The run did not finish (a policy stalled). Never swallowed silently."""


@dataclass
class Result:
    scenario: Scenario
    strategy: str
    metrics: dict
    passengers: list[dict]
    frames: list[dict]
    events: list[dict]
    decisions: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        scenario = self.scenario
        return {
            "scenario": {"name": scenario.name, "description": scenario.description, "bottom": scenario.bottom,
                         "top": scenario.top, "start_floor": scenario.start_floor},
            "strategy": self.strategy,
            "metrics": self.metrics,
            "passengers": self.passengers,
            "frames": self.frames,
            "events": self.events,
            "decisions": self.decisions,
        }


def _snapshot(world: World, tick: int, action: str) -> dict:
    return {
        "t": tick, "floor": world.floor, "dir": world.direction.label, "action": action,
        "onboard": [passenger.id for passenger in world.onboard],
        "waiting": [passenger.id for passenger in world.waiting],
    }


def _event_log(rows: list[dict]) -> list[dict]:
    timeline = []
    for row in rows:
        button = "DOWN" if row["dest"] < row["origin"] else "UP"
        timeline.append((row["requested"], 0,
                         f"{row['id']} presses {button} on floor {row['origin']} (wants floor {row['dest']})"))
        timeline.append((row["boarded"], 1, f"{row['id']} boards on floor {row['origin']} (waited {row['wait']})"))
        timeline.append((row["alighted"], 2, f"{row['id']} exits on floor {row['dest']} (rode {row['ride']})"))
    return [{"t": tick, "text": text} for tick, _, text in sorted(timeline)]


def simulate(scenario: Scenario, policy: Policy, max_ticks: int = 10_000) -> Result:
    world = World(scenario)
    frames = [_snapshot(world, 0, "start")]
    while not world.finished:
        if world.now >= max_ticks:
            raise SimulationError(f"{policy.name} did not finish {scenario.name!r} within {max_ticks} ticks")
        action = world.step(policy)
        frames.append(_snapshot(world, world.now, action))
    rows = passenger_rows(world, scenario.passengers)
    return Result(
        scenario=scenario,
        strategy=policy.name,
        metrics=compute_metrics(world, scenario.passengers),
        passengers=rows,
        frames=frames,
        events=_event_log(rows),
        decisions=list(getattr(policy, "decisions", [])),
    )
