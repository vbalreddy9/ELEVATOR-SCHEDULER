"""Dispatch policies.

A policy answers three questions, once per tick:
  plan(world)                - optionally re-decide its strategy for this tick
  riders_to_board(world)     - which of the people waiting at the car's floor board now?
  choose_direction(world)    - which way does the car go (UP / DOWN / IDLE)?

Baselines (also used as building blocks):
  FcfsPolicy   - one passenger at a time, oldest request first (no sharing).
  SstfPolicy   - always head for the nearest requested floor, ignoring direction.
  SweepPolicy  - LOOK / collective control: keep going while there is work ahead, board only
                 people going your way, reverse at the last request.

AdaptivePolicy simulates each candidate policy on a copy of the world, prices the outcome and
follows the cheapest one.
"""
from __future__ import annotations

import copy
import statistics
from dataclasses import dataclass
from typing import Callable

from .models import Direction, Passenger, direction_toward
from .world import World


def _target_floors(world: World) -> list[int]:
    """Floors the car still has a reason to visit: drop-offs and pick-ups."""
    return sorted({passenger.destination for passenger in world.onboard} | {passenger.origin for passenger in world.waiting})


def _sweep_floors(world: World) -> list[int]:
    """Floors a sweeping car must account for. People waiting at this floor also contribute their
    destination: a DOWN call here means the car should carry on downwards after pick-up."""
    destinations_of_those_here = {passenger.destination for passenger in world.waiting if passenger.origin == world.floor}
    return sorted({passenger.destination for passenger in world.onboard} | {passenger.origin for passenger in world.waiting}
                  | destinations_of_those_here)


def _waiting_here(world: World) -> list[Passenger]:
    return [passenger for passenger in world.waiting if passenger.origin == world.floor]


class Policy:
    name = "policy"

    def plan(self, world: World) -> None:
        """Default: nothing to plan."""

    def reset(self) -> None:
        """Forget any commitment (called when a policy is switched in)."""

    def riders_to_board(self, world: World) -> list[Passenger]:
        raise NotImplementedError

    def choose_direction(self, world: World) -> Direction:
        raise NotImplementedError


class FcfsPolicy(Policy):
    """Serve one passenger at a time in the order the buttons were pressed."""

    name = "fcfs"

    @staticmethod
    def _current_job(world: World) -> Passenger:
        return min(world.waiting + world.onboard, key=lambda passenger: (passenger.request_tick, passenger.id))

    def riders_to_board(self, world: World) -> list[Passenger]:
        if not world.waiting:
            return []
        job = self._current_job(world)
        return [job] if job in world.waiting and job.origin == world.floor else []

    def choose_direction(self, world: World) -> Direction:
        if not world.has_work:
            return Direction.IDLE
        job = self._current_job(world)
        target_floor = job.destination if job in world.onboard else job.origin
        return direction_toward(target_floor - world.floor)


class SstfPolicy(Policy):
    """Shortest-seek-time-first: go to whichever requested floor is nearest. Direction-blind."""

    name = "sstf"

    def riders_to_board(self, world: World) -> list[Passenger]:
        return _waiting_here(world)

    def choose_direction(self, world: World) -> Direction:
        candidate_floors = [floor for floor in _target_floors(world) if floor != world.floor]
        if not candidate_floors:
            return Direction.IDLE

        def preference(floor: int) -> tuple[int, int, int]:
            distance = abs(floor - world.floor)
            keeps_heading = direction_toward(floor - world.floor) == world.direction
            return distance, 0 if keeps_heading else 1, -floor      # ties: keep heading, then higher floor

        return direction_toward(min(candidate_floors, key=preference) - world.floor)


class SweepPolicy(Policy):
    """LOOK-style direction-aware control.

    `first` only matters when the car is empty and has work in both directions:
      keep - continue in the current direction (classic LOOK; nearest request if parked)
      up   - go up first
      down - go down first
    A car carrying passengers keeps its direction until nothing is left ahead.
    """

    def __init__(self, first: str = "keep") -> None:
        assert first in ("keep", "up", "down")
        self.first = first
        self.name = {"keep": "look", "up": "look-up-first", "down": "look-down-first"}[first]
        self._committed_direction: Direction | None = None   # held by an empty car until it runs out of work there

    def reset(self) -> None:
        self._committed_direction = None

    def heading(self, world: World) -> Direction:
        here = world.floor
        floors = _sweep_floors(world)
        work_above = any(floor > here for floor in floors)
        work_below = any(floor < here for floor in floors)
        if not work_above and not work_below:
            self._committed_direction = None
            return Direction.IDLE
        if not work_below:
            self._committed_direction = None
            return Direction.UP
        if not work_above:
            self._committed_direction = None
            return Direction.DOWN
        if world.onboard:
            self._committed_direction = None
            return direction_toward(world.onboard[0].destination - here)   # the first rider aboard decides the way
        if self._committed_direction is not None:      # empty car with work both ways: never flip-flop
            return self._committed_direction
        if self.first == "up":
            self._committed_direction = Direction.UP
        elif self.first == "down":
            self._committed_direction = Direction.DOWN
        elif world.direction != Direction.IDLE:
            return world.direction
        else:
            distance_up = min(floor for floor in floors if floor > here) - here
            distance_down = here - max(floor for floor in floors if floor < here)
            return Direction.UP if distance_up <= distance_down else Direction.DOWN
        return self._committed_direction

    def riders_to_board(self, world: World) -> list[Passenger]:
        waiting_here = _waiting_here(world)
        if not waiting_here:
            return []
        heading = self.heading(world)
        if heading == Direction.IDLE:                  # nothing else to do: take the oldest group
            heading = waiting_here[0].call_direction
        return [passenger for passenger in waiting_here if passenger.call_direction == heading]

    def choose_direction(self, world: World) -> Direction:
        return self.heading(world)


@dataclass(frozen=True)
class CostWeights:
    """How much each kind of badness costs. Waiting hurts most; aging makes long waits dearer."""

    wait: float = 1.0        # per tick a person still has to wait before boarding
    ride: float = 0.5        # per tick a person spends in the car
    travel: float = 0.2      # per floor of elevator movement (energy and wear)
    reversal: float = 1.0    # per change of direction
    aging: float = 0.05      # extra weight on waiting per tick already waited (prevents starvation)


MAX_ROLLOUT_TICKS = 2_000


def estimate_cost(world: World, policy: Policy, weights: CostWeights) -> float:
    """Price the future if `policy` ran from the current state (known requests only)."""
    rollout = world.clone_for_rollout()
    policy = copy.copy(policy)          # rollouts must never disturb the live policy's state
    known_passengers = world.waiting + world.onboard
    still_waiting = {passenger.id for passenger in world.waiting}
    ticks = 0
    while rollout.has_work:
        rollout.step(policy)
        ticks += 1
        if ticks > MAX_ROLLOUT_TICKS:
            raise RuntimeError(f"rollout of {policy.name} did not converge")
    cost = 0.0
    for passenger in known_passengers:
        board_time = rollout.board_time[passenger.id]
        alight_time = rollout.alight_time[passenger.id]
        if passenger.id in still_waiting:
            waited_so_far = world.now - passenger.request_tick
            cost += weights.wait * (1 + weights.aging * waited_so_far) * (board_time - world.now)
        cost += weights.ride * (alight_time - max(board_time, world.now))
    return cost + weights.travel * rollout.floors_moved + weights.reversal * rollout.reversals


class DemandParking:
    """Predictive parking: wait at the median origin of the most recent requests."""

    def __init__(self, window: int = 6) -> None:
        self.window = window

    def __call__(self, world: World) -> int | None:
        recent_origins = world.request_origins[-self.window:]
        return statistics.median_low(recent_origins) if recent_origins else None


def default_candidates() -> list[Policy]:
    """Strategies the adaptive dispatcher chooses between. All honour the direction rule:
    a rider is only boarded by a car that is, or is about to be, travelling their way."""
    return [SweepPolicy("keep"), SweepPolicy("up"), SweepPolicy("down")]


class AdaptivePolicy(Policy):
    """Rollout-based dispatcher: simulate each candidate, follow the cheapest.

    * Re-decides every tick, so a new request can change the plan immediately.
    * Hysteresis: it abandons the current strategy only if another is better by `hysteresis`.
    * Deterministic: ties go to the earliest candidate in the list.
    * Explainable: `decisions` records every choice with the cost of every alternative.
    """

    name = "adaptive"

    def __init__(
        self,
        weights: CostWeights | None = None,
        candidates: list[Policy] | None = None,
        parking: Callable[[World], int | None] | None = DemandParking(),
        hysteresis: float = 0.5,
    ) -> None:
        self.weights = weights or CostWeights()
        self.candidates = candidates or default_candidates()
        self.parking = parking
        self.hysteresis = hysteresis
        self.active: Policy | None = None
        self.decisions: list[dict] = []
        self._last_logged: tuple | None = None

    def plan(self, world: World) -> None:
        if not world.has_work:
            self.active = None
            return
        costs = [estimate_cost(world, candidate, self.weights) for candidate in self.candidates]
        best_index = min(range(len(costs)), key=lambda index: (costs[index], index))
        if self.active is not None and self.active in self.candidates:
            active_index = self.candidates.index(self.active)
            if costs[active_index] <= costs[best_index] + self.hysteresis:
                best_index = active_index
        chosen = self.candidates[best_index]
        if chosen is not self.active:
            chosen.reset()                              # a newly selected strategy starts fresh
        self.active = chosen
        pending_ids = frozenset(passenger.id for passenger in world.waiting + world.onboard)
        log_key = (self.active.name, pending_ids)
        if log_key != self._last_logged:                # log only when the choice or the request set changes
            self._last_logged = log_key
            self.decisions.append({
                "t": world.now,
                "floor": world.floor,
                "chosen": self.active.name,
                "costs": {candidate.name: round(costs[index], 2) for index, candidate in enumerate(self.candidates)},
                "pending": sorted(pending_ids),
            })

    def riders_to_board(self, world: World) -> list[Passenger]:
        return self.active.riders_to_board(world) if self.active else []

    def choose_direction(self, world: World) -> Direction:
        if self.active:
            return self.active.choose_direction(world)
        parking_floor = self.parking(world) if self.parking else None
        return direction_toward(parking_floor - world.floor) if parking_floor is not None else Direction.IDLE


STRATEGIES: dict[str, Callable[[], Policy]] = {
    "adaptive": AdaptivePolicy,
    "look": lambda: SweepPolicy("keep"),
    "sstf": SstfPolicy,
    "fcfs": FcfsPolicy,
}


def make_policy(name: str) -> Policy:
    try:
        return STRATEGIES[name]()
    except KeyError:
        raise ValueError(f"unknown strategy {name!r}; choose from {sorted(STRATEGIES)}") from None
