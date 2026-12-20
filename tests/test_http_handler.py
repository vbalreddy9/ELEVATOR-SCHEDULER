"""Exercise the real HTTP handler over an in-memory socket pair (no port needed)."""
import json
import socket
import threading

from elevator.server import Handler


def roundtrip(request: bytes) -> bytes:
    """Feed raw bytes to the real handler and return its raw response."""
    client, server_side = socket.socketpair()

    def serve():                                     # serves exactly one request, then closes
        Handler(server_side, ("127.0.0.1", 0), None)
        server_side.close()

    server_thread = threading.Thread(target=serve)
    server_thread.start()
    client.sendall(request)
    raw = b""
    while chunk := client.recv(65536):
        raw += chunk
    server_thread.join(timeout=5)
    client.close()
    return raw


def http(method, path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else b""
    raw = roundtrip(f"{method} {path} HTTP/1.0\r\nHost: test\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
    head, _, data = raw.partition(b"\r\n\r\n")
    return int(head.split()[1]), head, data


def test_index_page_is_served():
    status, head, data = http("GET", "/")
    assert status == 200 and b"text/html" in head and b"Elevator scheduler" in data


def test_run_endpoint_returns_json():
    status, _, data = http("GET", "/api/run?scenario=brief-car-at-ground&strategy=adaptive")
    assert status == 200 and json.loads(data)["metrics"]["passengers"] == 2


def test_post_custom_scenario_is_validated():
    bad = {"scenario": {"passengers": [{"id": "X", "origin": 4, "dest": 99, "t": 0}]}, "strategy": "adaptive"}
    status, _, data = http("POST", "/api/run", bad)
    assert status == 400 and "invalid scenario" in json.loads(data)["error"]
    good = {"scenario": {"passengers": [{"id": "X", "origin": 4, "dest": 1, "t": 0}]}, "strategy": "look"}
    assert http("POST", "/api/run", good)[0] == 200


def test_unknown_routes_and_names():
    assert http("GET", "/etc/passwd")[0] == 404
    assert http("GET", "/api/run?scenario=nope&strategy=adaptive")[0] == 404


def test_malformed_json_body_is_a_400_not_a_crash():
    raw = roundtrip(b"POST /api/run HTTP/1.0\r\nContent-Length: 5\r\n\r\n{nope")
    assert raw.split()[1] == b"400"


# ------------------------------------------------------------------ LLM endpoints
def test_scenario_generation_without_a_key_is_503(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    status, _, data = http("POST", "/api/llm/scenario", {"text": "two people"})
    assert status == 503 and "ANTHROPIC_API_KEY" in json.loads(data)["error"]


def test_scenario_generation_with_fake_llm(monkeypatch):
    from elevator import server
    from elevator.llm import FakeClient
    reply = json.dumps({"passengers": [{"id": "Z", "origin": 4, "dest": 0, "t": 0}], "name": "gen"})
    monkeypatch.setattr(server, "get_client", lambda: FakeClient(reply))
    status, _, data = http("POST", "/api/llm/scenario", {"text": "one person on 4 going down"})
    assert status == 200 and json.loads(data)["scenario"]["passengers"][0]["id"] == "Z"


def test_scenario_generation_validation_failure_is_422(monkeypatch):
    from elevator import server
    from elevator.llm import FakeClient
    monkeypatch.setattr(server, "get_client", lambda: FakeClient("nope", "nope", "nope"))
    assert http("POST", "/api/llm/scenario", {"text": "x"})[0] == 422
