"""python -m elevator <command>   (list | demo | compare | serve)"""
from __future__ import annotations

import argparse
import os

from .policies import STRATEGIES, make_policy
from .scenarios import SCENARIOS
from .simulation import simulate


def _demo(name: str, strategy: str) -> None:
    scenario = SCENARIOS[name]
    result = simulate(scenario, make_policy(strategy))
    print(f"{scenario.name}: {scenario.description}\nstrategy = {result.strategy}\n")
    for event in result.events:
        print(f"  t={event['t']:>3}  {event['text']}")
    if result.decisions:
        print("\nDecisions (cost of each priced alternative, lower wins):")
        for decision in result.decisions:
            print(f"  t={decision['t']:>3} floor {decision['floor']} -> {decision['chosen']:<14} "
                  f"{decision['costs']}  pending={decision['pending']}")
    metrics = result.metrics
    print(f"\navg wait {metrics['avg_wait']} | p95 wait {metrics['p95_wait']} | avg journey {metrics['avg_total']} | "
          f"floors moved {metrics['floors_moved']} | reversals {metrics['reversals']} | finished at t={metrics['finished_at']}")


def _compare(name: str) -> None:
    scenario = SCENARIOS[name]
    print(f"{scenario.name}: {scenario.description}\n")
    print(f"{'strategy':<18}{'avg wait':>9}{'avg ride':>9}{'journey':>9}{'p95':>6}{'moved':>7}{'rev':>5}{'finish':>8}{'wrong-way':>11}")
    for strategy in STRATEGIES:
        metrics = simulate(scenario, make_policy(strategy)).metrics
        print(f"{strategy:<18}{metrics['avg_wait']:>9}{metrics['avg_ride']:>9}{metrics['avg_total']:>9}"
              f"{metrics['p95_wait']:>6}{metrics['floors_moved']:>7}{metrics['reversals']:>5}"
              f"{metrics['finished_at']:>8}{metrics['wrong_way_rides']:>11}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="elevator")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list built-in scenarios and strategies")
    demo = commands.add_parser("demo", help="run one scenario and print the story")
    demo.add_argument("scenario", nargs="?", default="brief-car-at-ground", choices=sorted(SCENARIOS))
    demo.add_argument("--strategy", default="adaptive", choices=sorted(STRATEGIES))
    compare = commands.add_parser("compare", help="compare all strategies on one scenario")
    compare.add_argument("scenario", nargs="?", default="eight-people-peak", choices=sorted(SCENARIOS))
    serve_command = commands.add_parser("serve", help="start the visualiser")
    serve_command.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to accept outside connections")
    serve_command.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)),
                               help="defaults to the PORT environment variable, else 8000")
    args = parser.parse_args()
    if args.command == "list":
        print("scenarios:", *sorted(SCENARIOS), sep="\n  ")
        print("strategies:", *STRATEGIES, sep="\n  ")
    elif args.command == "demo":
        _demo(args.scenario, args.strategy)
    elif args.command == "compare":
        _compare(args.scenario)
    else:
        from .server import serve
        serve(args.port, args.host)


if __name__ == "__main__":
    main()
