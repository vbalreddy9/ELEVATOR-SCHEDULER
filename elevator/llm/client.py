"""LLM access behind one tiny interface.

Only `complete(system, user) -> str` is needed, so providers are swappable and tests use a
scripted fake. Nothing here knows about elevators, and nothing in the core imports this package.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Protocol

import re

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_MODEL_ID = re.compile(r"^[A-Za-z0-9._-]+$")   # the model id goes into a URL path: refuse anything else
MAX_REPLY_CHARS = 20_000


class LLMError(RuntimeError):
    """The model call failed or returned something unusable."""


class LLMUnavailable(LLMError):
    """No LLM is configured (e.g. no API key). Callers fall back or report 503."""


class LLMClient(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


class NullClient:
    """Used when no key is configured: every call says so, nothing is sent anywhere."""

    name = "none"

    def complete(self, system: str, user: str) -> str:
        raise LLMUnavailable("no LLM configured: set ANTHROPIC_API_KEY or GEMINI_API_KEY to enable this feature")


def _post_json(url: str, headers: dict, payload: dict, timeout: float) -> dict:
    """POST JSON, return the decoded reply. Errors never include the URL, headers or key."""
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={**headers, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(MAX_REPLY_CHARS * 4))
    except urllib.error.HTTPError as error:
        raise LLMError(f"LLM request failed with HTTP {error.code}") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        raise LLMError("LLM request failed (network error or bad response)") from None


class AnthropicClient:
    """Minimal Messages API client using only the standard library."""

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, timeout: float = 30.0,
                 max_tokens: int = 1024) -> None:
        self._key = api_key                 # never logged, never put in error messages
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.name = f"anthropic:{model}"

    def complete(self, system: str, user: str) -> str:
        data = _post_json(API_URL, {"x-api-key": self._key, "anthropic-version": "2023-06-01"}, {
            "model": self.model, "max_tokens": self.max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}],
        }, self.timeout)
        try:
            text = "".join(block["text"] for block in data["content"] if block.get("type") == "text")
        except (KeyError, TypeError):
            raise LLMError("LLM response had an unexpected shape") from None
        if not text.strip():
            raise LLMError("LLM returned an empty reply")
        return text[:MAX_REPLY_CHARS]


class GeminiClient:
    """Google Gemini generateContent client (free tier available), standard library only."""

    def __init__(self, api_key: str, model: str = GEMINI_DEFAULT_MODEL, timeout: float = 30.0,
                 max_tokens: int = 4096) -> None:
        if not _MODEL_ID.match(model):
            raise LLMError("invalid model id")
        self._key = api_key                 # sent in a header (not the URL); never logged or put in errors
        self.model = model
        self.timeout = timeout
        self.max_tokens = max_tokens        # generous: thinking models spend part of this before answering
        self.name = f"gemini:{model}"

    def complete(self, system: str, user: str) -> str:
        data = _post_json(GEMINI_URL.format(model=self.model), {"x-goog-api-key": self._key}, {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": self.max_tokens},
        }, self.timeout)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(part["text"] for part in parts if "text" in part and not part.get("thought"))
        except (KeyError, IndexError, TypeError):
            raise LLMError("LLM response had an unexpected shape") from None
        if not text.strip():
            raise LLMError("LLM returned an empty reply")
        return text[:MAX_REPLY_CHARS]


class FakeClient:
    """Scripted replies for tests. Records every prompt so tests can inspect them."""

    name = "fake"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.replies:
            raise LLMError("fake client has no more scripted replies")
        return self.replies.pop(0)


def get_client() -> LLMClient:
    """Real client if a key is set (ANTHROPIC_API_KEY first, then GEMINI_API_KEY), otherwise the null client."""
    model = os.environ.get("ELEVATOR_LLM_MODEL", "").strip()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        return AnthropicClient(key, model or DEFAULT_MODEL)
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return GeminiClient(key, model or GEMINI_DEFAULT_MODEL)
    return NullClient()
