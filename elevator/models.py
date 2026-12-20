"""Domain model: directions, passengers and scenarios. Pure data, no behaviour."""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Direction(IntEnum):
    DOWN = -1
    IDLE = 0
    UP = 1

    @property
    def label(self) -> str:
        return self.name.lower()


def direction_toward(offset: int) -> Direction:
    """Direction of travel for a signed floor offset (positive is up)."""
    return Direction.UP if offset > 0 else Direction.DOWN if offset < 0 else Direction.IDLE


@dataclass(frozen=True)
class Passenger:
    """A rider who presses the hall button at `origin` at `request_tick` and wants to reach `destination`."""

    id: str
    origin: int
    destination: int
    request_tick: int

    def __post_init__(self) -> None:
        if self.origin == self.destination:
            raise ValueError(f"passenger {self.id}: origin and destination are both {self.origin}")
        if self.request_tick < 0:
            raise ValueError(f"passenger {self.id}: request time must be >= 0")

    @property
    def call_direction(self) -> Direction:
        """The hall button this passenger presses (UP or DOWN)."""
        return direction_toward(self.destination - self.origin)


@dataclass(frozen=True)
class Scenario:
    """A building, the elevator's starting state and the passengers who will show up."""

    name: str
    description: str
    passengers: tuple[Passenger, ...]
    bottom: int = 0
    top: int = 5
    start_floor: int = 0
    start_direction: Direction = Direction.IDLE

    def __post_init__(self) -> None:
        if self.top <= self.bottom:
            raise ValueError("top floor must be above bottom floor")
        if not self.bottom <= self.start_floor <= self.top:
            raise ValueError(f"start floor {self.start_floor} is outside the building")
        passenger_ids = [passenger.id for passenger in self.passengers]
        if len(passenger_ids) != len(set(passenger_ids)):
            raise ValueError("passenger ids must be unique")
        for passenger in self.passengers:
            for floor in (passenger.origin, passenger.destination):
                if not self.bottom <= floor <= self.top:
                    raise ValueError(f"passenger {passenger.id}: floor {floor} is outside the building")
