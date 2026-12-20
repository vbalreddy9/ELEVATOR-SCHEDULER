"""Tiny standard-library HTTP server: serves the visualiser and a JSON API.

The API functions below are plain functions (no sockets), so they are unit-tested directly.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .llm import AuthoringError, LLMError, LLMUnavailable, get_client, scenario_from_text
from .policies import STRATEGIES, make_policy
from .scenarios import SCENARIOS, ScenarioError, parse_scenario
from .simulation import simulate

UI_FILE = Path(__file__).resolve().parent.parent / "ui" / "index.html"
MAX_BODY = 256 * 1024


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _scenario_json(scenario) -> dict:
    return {
        "name": scenario.name, "description": scenario.description, "bottom": scenario.bottom, "top": scenario.top,
        "start_floor": scenario.start_floor, "start_dir": scenario.start_direction.label,
        "passengers": [{"id": passenger.id, "origin": passenger.origin, "dest": passenger.destination, "t": passenger.request_tick}
                       for passenger in scenario.passengers],
    }


def api_catalog() -> dict:
    return {"scenarios": [_scenario_json(scenario) for scenario in SCENARIOS.values()], "strategies": list(STRATEGIES)}


def _resolve(scenario_name: str | None, custom: dict | None):
    if custom is not None:
        try:
            return parse_scenario(custom)
        except ScenarioError as error:
            raise ApiError(f"invalid scenario: {error}") from None
    if scenario_name not in SCENARIOS:
        raise ApiError(f"unknown scenario {scenario_name!r}", 404)
    return SCENARIOS[scenario_name]


def _policy(name: str):
    if name not in STRATEGIES:
        raise ApiError(f"unknown strategy {name!r}", 404)
    return make_policy(name)


def api_run(scenario_name: str | None, strategy: str, custom: dict | None = None) -> dict:
    scenario = _resolve(scenario_name, custom)
    return simulate(scenario, _policy(strategy)).to_dict()


def api_compare(scenario_name: str | None, custom: dict | None = None) -> dict:
    scenario = _resolve(scenario_name, custom)
    return {"scenario": scenario.name,
            "metrics": {name: simulate(scenario, make_policy(name)).metrics for name in STRATEGIES}}


def _llm_call(action):
    """Translate LLM-layer failures into clean API errors (no internals, no secrets)."""
    try:
        return action()
    except LLMUnavailable as error:
        raise ApiError(str(error), 503) from None
    except AuthoringError as error:
        raise ApiError(str(error), 422) from None
    except LLMError as error:
        raise ApiError(str(error), 502) from None


def api_llm_scenario(text) -> dict:
    if not isinstance(text, str):
        raise ApiError("text must be a string")
    scenario = _llm_call(lambda: scenario_from_text(text, get_client()))
    return {"scenario": _scenario_json(scenario)}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json")

    def _dispatch(self, method: str) -> None:
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            body = None
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    raise ApiError("request body too large", 413)
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    raise ApiError("body must be valid JSON") from None
                if not isinstance(body, dict):
                    raise ApiError("body must be a JSON object")
            if method == "GET" and url.path in ("/", "/index.html"):
                return self._send(200, UI_FILE.read_bytes(), "text/html; charset=utf-8")
            if method == "GET" and url.path == "/api/catalog":
                return self._json(200, api_catalog())
            if url.path == "/api/run":
                params = body if body is not None else query
                requested = params.get("scenario")
                return self._json(200, api_run(requested if isinstance(requested, str) else None,
                                               params.get("strategy", "adaptive"),
                                               requested if isinstance(requested, dict) else None))
            if method == "POST" and url.path == "/api/llm/scenario":
                return self._json(200, api_llm_scenario(body.get("text")))
            if url.path == "/api/compare":
                params = body if body is not None else query
                requested = params.get("scenario")
                return self._json(200, api_compare(requested if isinstance(requested, str) else None,
                                                   requested if isinstance(requested, dict) else None))
            raise ApiError("not found", 404)
        except ApiError as error:
            self._json(error.status, {"error": str(error)})
        except Exception:                                   # never leak internals to the client
            self._json(500, {"error": "internal error"})

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def log_message(self, format, *args) -> None:  # keep the console quiet
        pass


def serve(port: int = 8000, host: str = "127.0.0.1") -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Elevator scheduler UI on http://{host}:{port}  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        httpd.server_close()
