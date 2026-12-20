"""Optional LLM helper: turns plain English into a validated scenario. Never in the control loop."""
from .authoring import AuthoringError, scenario_from_text
from .client import AnthropicClient, FakeClient, GeminiClient, LLMClient, LLMError, LLMUnavailable, NullClient, get_client

__all__ = ["AnthropicClient", "AuthoringError", "FakeClient", "GeminiClient", "LLMClient", "LLMError", "LLMUnavailable",
           "NullClient", "get_client", "scenario_from_text"]
