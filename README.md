# Elevator Scheduler

An intelligent elevator scheduling system implementing an adaptive, direction-aware optimization algorithm to minimize passenger waiting time, travel distance, and unnecessary direction changes. Features dynamic request handling, real-time elevator simulation, and Ai-assisted custom scenario generation and implementation.
## Run it

Requires Python 3.10+. Nothing to install: the application uses only the standard library.

```bash
python3 -m elevator serve      # then open http://127.0.0.1:8000
python3 -m elevator demo       # the brief's scenario (A on 5, B on 3, both DOWN), narrated in the terminal
pip install pytest && python3 -m pytest -q     # 94 tests; pytest is needed only for these
```

To deploy on a host such as Render, use build command `pip install .` and start command
`python3 -m elevator serve --host 0.0.0.0` (the port is read from the `PORT` environment variable).

After changing a Python file, restart the server. The page itself reloads when you refresh the browser.

## What you see on the page

* **Building (top left).** Six floors with the car moving between them. Queued riders appear as chips beside their floor
  with an arrow for the direction they pressed. The car pulses while its doors are open. Choose a scenario from the
  dropdown, then use **Play**, **Step**, **Reset**, the slider and the speed control. This view always uses the
  `adaptive` strategy.
* **What happened.** A running log of the same run: who pressed, who boarded, who got off, and when.
* **AI assistant.** Type a scenario in plain English and press **Generate scenario**. It is validated and added to the
  scenario dropdowns as "custom (AI)", ready to play. This needs an API key (see below); everything else does not.
* **Passenger details.** One row per rider with request, boarding and exit times, filled in as playback reaches them.
* **Compare with other strategies (bottom).** **Show comparison** opens a panel with its own scenario and strategy
  dropdowns, a smaller building with its own playback, and a table of all four strategies: average wait, ride, journey,
  95th-percentile wait, floors travelled, reversals, finish time and wrong-way rides. The best strategy in each column is
  underlined, and a one-line verdict names the best overall.

**Why one strategy is not ranked.** `sstf` (nearest request first) often shows a short average wait, but it does so by
carrying riders away from where they want to go. The table tags it "breaks direction rule" and leaves it out of the
ranking, because the brief asks for less wasted movement.

**Optional AI key.** Set it in the terminal before starting the server, and never put it in a file:

```bash
export GEMINI_API_KEY="your-key"    # Google Gemini, free tier available
python3 -m elevator serve
```

`ANTHROPIC_API_KEY` works instead if you prefer Anthropic. Without a key the page works as normal and only
**Generate scenario** reports that no key is set.

## The four strategies

| Name | How it decides |
|---|---|
| `fcfs` | One passenger at a time, oldest request first. The naive baseline. |
| `sstf` | Always goes to the nearest request, ignoring direction. |
| `look` | Keeps going one way while there is work ahead, boards only riders going that way, then reverses. |
| **`adaptive`** | **The solution.** Each tick it plays three candidate plans (`look`, `look` up-first, `look` down-first) forward on a copy of the building, scores them, and follows the cheapest. |

## How `adaptive` decides

Time is measured in ticks. Each tick the car moves one floor, stops to let people off and on, or waits.
The same simulation step runs both the real elevator and the look-ahead copies, so a plan's score is what would
actually happen given the requests known so far.

A plan's cost is the sum of waiting time, riding time (half weight), floors travelled (0.2 weight) and reversals.
The longer someone has waited, the more their waiting counts, so nobody is starved. To avoid flip-flopping it switches
plans only when another is clearly better, and an empty car that picks a direction keeps it until that work is done.
When idle, the car waits near the floor where recent requests started. Every decision is logged with the cost of
each alternative.

## Design choices

* **Deterministic core.** The same input always gives the same run, which makes it testable and the comparison fair.
* **AI only builds scenarios.** An AI model deciding where the car goes would add latency, vary between runs and could
  not be proven safe. The AI is used only to turn text into a scenario, which is checked by a strict validator before use.
* **Standard library only.** `http.server` and one HTML file with no build step: a reviewer can run it in seconds.

```mermaid
flowchart LR
    Page["Browser page<br/>ui/index.html"] -- "JSON request" --> Server["HTTP server<br/>server.py"]
    AI["AI scenario builder<br/>(optional)"] -. "scenario JSON" .-> Server
    Server --> Check["Scenario validator"]
    Check --> Sim["Simulation<br/>runs the ticks"]
    CLI["Command line<br/>demo / compare"] --> Sim
    Sim <--> World["World<br/>car, queues, clock"]
    World <--> Strategy["Strategy<br/>fcfs / sstf / look / adaptive"]
    Sim --> Metrics["Metrics<br/>waits, floors, reversals"]
    Metrics -- "frames, events, metrics" --> Server
    Server -- "JSON response" --> Page
```

## Project layout

```
elevator/       the scheduler, simulator, server and AI client (standard library only)
  policies.py   the four strategies and the cost function
  world.py      the car, the queues and the tick clock
  scenarios.py  built-in scenarios and input validation
  server.py     HTTP server and JSON API for the page
ui/index.html   the page (one file, no build step)
benchmarks/     strategy comparison on built-in and random traffic
tests/          94 tests
```

## Results

On the brief's scenario `adaptive` and `look` both finish in 12 ticks with an average wait of 6.5. `fcfs` has an
average wait of 10.

Across 100 random down-peak scenarios of 8 riders, `adaptive` has the best average journey among strategies that
respect direction (9.03 against 9.28 for `look` and 19.93 for `fcfs`). Its edge over `look` is small on random
traffic and large when an empty car is facing away from the work (finish tick 8 against 17). On the brief's own cases it
matches the best possible result under the direction rule. It is not claimed to be optimal in general.
`python3 -m benchmarks.run` prints the full tables.

## Limits

* One elevator with unlimited capacity. Multiple cars and capacity limits are the natural next steps.
* The scheduler knows only the requests made so far.
* The Anthropic and Gemini connections are tested with mocked responses and have not been run against the live services.
* The page loads the Inter font from Google Fonts and falls back to the system font when offline.
