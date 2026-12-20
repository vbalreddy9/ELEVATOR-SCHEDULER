"""Compare every strategy on the built-in scenarios and on many seeded random ones.

    python -m benchmarks.run                 # print markdown tables
    python -m benchmarks.run --seeds 200
"""
from __future__ import annotations

import argparse
import statistics

from elevator import SCENARIOS, STRATEGIES, make_policy, random_scenario, simulate

PROFILES = ("down-peak", "up-peak", "mixed")
COLUMNS = [("avg_wait", "avg wait"), ("avg_ride", "avg ride"), ("avg_total", "avg journey"), ("p95_wait", "p95 wait"),
           ("max_wait", "max wait"), ("floors_moved", "floors moved"), ("reversals", "reversals"),
           ("finished_at", "finish tick"), ("wrong_way_rides", "wrong-way rides")]


def _table(rows: dict[str, dict]) -> list[str]:
    out = ["| strategy | " + " | ".join(label for _, label in COLUMNS) + " |",
           "|---|" + "---|" * len(COLUMNS)]
    for name, metrics in rows.items():
        cells = (f"{metrics[key]:.2f}".rstrip("0").rstrip(".") for key, _ in COLUMNS)
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    return out


def fixed_scenarios() -> list[str]:
    lines = ["## Built-in scenarios", ""]
    for name, scenario in SCENARIOS.items():
        lines += [f"### {name}", f"_{scenario.description}_", ""]
        lines += _table({strategy: simulate(scenario, make_policy(strategy)).metrics for strategy in STRATEGIES}) + [""]
    return lines


def random_batches(seeds: int, riders: int) -> list[str]:
    lines = [f"## Random traffic ({seeds} seeded scenarios per profile, {riders} riders each, mean over scenarios)", ""]
    for profile in PROFILES:
        results_by_strategy = {strategy: [] for strategy in STRATEGIES}
        for seed in range(seeds):
            scenario = random_scenario(seed, n=riders, profile=profile)
            for strategy in STRATEGIES:
                results_by_strategy[strategy].append(simulate(scenario, make_policy(strategy)).metrics)
        lines += [f"### {profile}", ""]
        lines += _table({strategy: {key: statistics.fmean(metrics[key] for metrics in all_metrics) for key, _ in COLUMNS}
                         for strategy, all_metrics in results_by_strategy.items()})
        lines.append("")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--riders", type=int, default=8)
    args = parser.parse_args()
    lines = ["# Benchmarks", "",
             "Times are ticks; lower is better everywhere. 'journey' = wait + ride. 'wrong-way rides' = rider-ticks "
             "spent being carried further from the rider's own destination (0 under the direction rule). "
             "Results are deterministic (seeded).", ""]
    lines += fixed_scenarios() + random_batches(args.seeds, args.riders)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
