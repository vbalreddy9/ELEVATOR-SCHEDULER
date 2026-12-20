import pytest

from elevator import SCENARIOS, make_policy, simulate


@pytest.fixture(autouse=True)
def _no_real_llm_keys(monkeypatch):
    """Tests must behave the same whatever keys are exported in the developer's shell."""
    for var in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "ELEVATOR_LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def run():
    """run(scenario_name_or_obj, strategy) -> Result"""
    def _run(scenario, strategy="adaptive"):
        resolved = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
        return simulate(resolved, make_policy(strategy))
    return _run


def boarded(result):
    """Passenger ids in the order they boarded."""
    return [r["id"] for r in sorted(result.passengers, key=lambda r: (r["boarded"], r["id"]))]


def row(result, pid):
    return next(r for r in result.passengers if r["id"] == pid)
