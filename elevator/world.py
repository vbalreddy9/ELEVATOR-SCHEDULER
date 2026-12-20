"""The simulated world: one elevator car, the people waiting for it and a tick clock.

Time model (integer ticks):
  * Each tick the car does exactly one thing: stop (people alight, then board),
    move one floor, or stay idle.
  * A car that arrives at a floor at the end of tick t starts tick t+1 there. If anybody must
    alight or is allowed to board, that tick is a stop and records the board and alight times.
  * The same `step` drives the real run and the look-ahead rollouts, so a cost estimate is
    exactly what would happen given the requests known so far.
"""
from __future__ import annotations

from .models import Direction, Passenger, Scenario


class World:
    def __init__(self, scenario: Scenario) -> None:
        self.bottom = scenario.bottom
        self.top = scenario.top
        self.floor = scenario.start_floor
        self.direction = scenario.start_direction      # last travel direction; IDLE when parked
        self.now = 0
        self.waiting: list[Passenger] = []             # pressed the button, not yet aboard (arrival order)
        self.onboard: list[Passenger] = []             # in the car (boarding order)
        self.arrivals: list[Passenger] = sorted(
            scenario.passengers, key=lambda passenger: (passenger.request_tick, passenger.id))
        self.board_time: dict[str, int] = {}
        self.alight_time: dict[str, int] = {}
        self.request_origins: list[int] = []           # history used by predictive parking
        self.floors_moved = 0                          # floors travelled while there was work to do
        self.floors_repositioned = 0                   # floors travelled while parking (no work)
        self.reversals = 0
        self.wrong_way_ticks = 0                       # rider-ticks spent being carried away from one's destination
        self.stops = 0
        self.idle_ticks = 0
        self._last_direction = Direction.IDLE

    @property
    def has_work(self) -> bool:
        return bool(self.waiting or self.onboard)

    @property
    def finished(self) -> bool:
        return not self.has_work and not self.arrivals

    def clone_for_rollout(self) -> "World":
        """Independent copy that knows only the requests made so far (no future arrivals)."""
        clone = World.__new__(World)
        clone.__dict__.update(self.__dict__)
        clone.waiting = list(self.waiting)
        clone.onboard = list(self.onboard)
        clone.arrivals = []
        clone.board_time = dict(self.board_time)
        clone.alight_time = dict(self.alight_time)
        clone.request_origins = list(self.request_origins)
        clone.floors_moved = clone.floors_repositioned = clone.reversals = 0
        clone.stops = clone.idle_ticks = clone.wrong_way_ticks = 0
        return clone

    def step(self, policy) -> str:
        """Advance the clock by one tick under `policy`; returns the action taken."""
        self._admit_new_requests()
        policy.plan(self)
        action = self._serve_stop(policy) or self._move_car(policy)
        self.now += 1
        return action

    def _admit_new_requests(self) -> None:
        while self.arrivals and self.arrivals[0].request_tick <= self.now:
            passenger = self.arrivals.pop(0)
            self.waiting.append(passenger)
            self.request_origins.append(passenger.origin)

    def _serve_stop(self, policy) -> str | None:
        """People alight first, then the policy's chosen riders board. Returns None if nobody did."""
        alighting = [passenger for passenger in self.onboard if passenger.destination == self.floor]
        for passenger in alighting:
            self.onboard.remove(passenger)
            self.alight_time[passenger.id] = self.now
        boarding = policy.riders_to_board(self)
        for passenger in boarding:
            assert passenger.origin == self.floor, "policy tried to board someone from another floor"
            self.waiting.remove(passenger)
            self.onboard.append(passenger)
            self.board_time[passenger.id] = self.now
        if not alighting and not boarding:
            return None
        self.stops += 1
        return "dwell"

    def _move_car(self, policy) -> str:
        direction = policy.choose_direction(self)
        if direction == Direction.IDLE:
            self.direction = Direction.IDLE
            self._last_direction = Direction.IDLE
            self.idle_ticks += 1
            return "idle"
        next_floor = self.floor + int(direction)
        if not self.bottom <= next_floor <= self.top:
            raise RuntimeError(f"policy {policy.name} tried to leave the shaft ({self.floor} -> {next_floor})")
        if self.has_work:
            self.floors_moved += 1
        else:
            self.floors_repositioned += 1
        if self._last_direction not in (Direction.IDLE, direction):
            self.reversals += 1
        self.wrong_way_ticks += sum(
            1 for passenger in self.onboard
            if abs(next_floor - passenger.destination) > abs(self.floor - passenger.destination))
        self._last_direction = direction
        self.direction = direction
        self.floor = next_floor
        return f"move {direction.label}"
