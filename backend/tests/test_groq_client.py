from typing import Any

import pytest

from app.services.llm.base import LLMClient, LLMUnavailableError
from app.services.llm.fallback import generate_with_fallback
from app.services.llm.groq import GroqClient


class GeminiQuotaExceeded(LLMClient):
    @property
    def name(self) -> str:
        return "gemini:test"

    def generate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        raise LLMUnavailableError("Gemini quota exhausted")


def test_generate_json_uses_json_mode_and_parses_choice(monkeypatch):
    client = GroqClient(api_key="test-key", model="openai/gpt-oss-20b")
    requests = []

    def fake_post(payload):
        requests.append(payload)
        return {
            "choices": [
                {"message": {"content": '{"skills":["python"]}'}}
            ]
        }

    monkeypatch.setattr(client, "_post", fake_post)
    schema = {"type": "object", "properties": {"skills": {"type": "array"}}}

    result = client.generate_json("system", "prompt", schema)

    assert result == {"skills": ["python"]}
    assert requests[0]["model"] == "openai/gpt-oss-20b"
    assert requests[0]["response_format"] == {"type": "json_object"}
    assert '"properties"' in requests[0]["messages"][0]["content"]


def test_groq_is_used_after_gemini_quota_error(monkeypatch):
    groq = GroqClient(api_key="test-key", model="openai/gpt-oss-20b")

    def fake_post(payload):
        return {
            "choices": [
                {"message": {"content": '{"skills":[]}'}}
            ]
        }

    monkeypatch.setattr(groq, "_post", fake_post)

    result, provider = generate_with_fallback(
        [GeminiQuotaExceeded(), groq],
        "system",
        "prompt",
        {"type": "object"},
    )

    assert result == {"skills": []}
    assert provider == "groq:openai/gpt-oss-20b"
