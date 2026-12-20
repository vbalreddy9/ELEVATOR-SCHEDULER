"""Service-quality metrics computed from a finished world."""
from __future__ import annotations

import math

from .models import Passenger
from .world import World


def percentile(values: list[int], percent: float) -> float:
    """Nearest-rank percentile (deterministic, no interpolation)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)])


def passenger_rows(world: World, passengers: list[Passenger] | tuple[Passenger, ...]) -> list[dict]:
    rows = []
    for passenger in sorted(passengers, key=lambda passenger: (passenger.request_tick, passenger.id)):
        board_time = world.board_time[passenger.id]
        alight_time = world.alight_time[passenger.id]
        rows.append({
            "id": passenger.id, "origin": passenger.origin, "dest": passenger.destination,
            "requested": passenger.request_tick, "boarded": board_time, "alighted": alight_time,
            "wait": board_time - passenger.request_tick, "ride": alight_time - board_time,
            "total": alight_time - passenger.request_tick,
        })
    return rows


def compute_metrics(world: World, passengers) -> dict:
    rows = passenger_rows(world, passengers)
    count = len(rows) or 1
    waits = [row["wait"] for row in rows]
    return {
        "passengers": len(rows),
        "avg_wait": round(sum(waits) / count, 2),
        "p95_wait": percentile(waits, 95),
        "max_wait": max(waits, default=0),
        "avg_ride": round(sum(row["ride"] for row in rows) / count, 2),
        "avg_total": round(sum(row["total"] for row in rows) / count, 2),
        "floors_moved": world.floors_moved,
        "floors_repositioned": world.floors_repositioned,
        "reversals": world.reversals,
        "wrong_way_rides": world.wrong_way_ticks,
        "stops": world.stops,
        "finished_at": max((row["alighted"] for row in rows), default=0),
    }
